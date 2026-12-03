# -*- coding: utf-8 -*-
"""
折页几何引擎
============

本模块不硬编码任何页序表，而是把一张大纸抽象成 W×H 个成品面板网格，
然后逐折模拟真实折页过程：

* 每个面板记录折叠后的平面坐标 p、面内朝向矩阵 M（2×2，只含 0/±1）、
  当前纸面朝向 s（+1 正面 / -1 反面）、以及在叠堆中的层级 z。
* 一折就是一次空间翻转：运动侧面板对折线做镜像反射（M 左乘反射矩阵，
  s 变号），叠堆顺序整体反转后按“折上/折下”决定落在静止侧的上方或下方。
* 全部折完后，按叠堆层级得到书帖从外到内的叶片(leaf)顺序；页码按
  翻叶阅读顺序（每叶两页：先奇数后偶数）自然落位。
* 每面印版旋转角由 R(θ) = (diag(1,s)·M)^T 导出，保证折起后字头朝向正确。

垂直交叉折（right-angle）、平行风琴折（accordion）、平行包心折（roll）
只是折轴序列与折向序列不同，走同一套几何代码。
"""

from dataclasses import dataclass, field
from typing import List, Optional, Tuple

# 2×2 矩阵用二元组表示：(a, b, c, d) 对应 [[a,b],[c,d]]
Mat = Tuple[int, int, int, int]
Vec = Tuple[int, int]


def mmul(A: Mat, B: Mat) -> Mat:
    a, b, c, d = A
    e, f, g, h = B
    return (a * e + b * g, a * f + b * h,
            c * e + d * g, c * f + d * h)


def mvec(A: Mat, v: Vec) -> Vec:
    a, b, c, d = A
    x, y = v
    return (a * x + b * y, c * x + d * y)


def rot_angle(M: Mat) -> int:
    """纯旋转矩阵（行列式 +1，元素为 0/±1）对应的角度，返回 0/90/180/270。"""
    a, b, _, _ = M
    if (a, b) == (1, 0):
        return 0
    if (a, b) == (0, 1):
        return 90
    if (a, b) == (-1, 0):
        return 180
    return 270


def transpose(M: Mat) -> Mat:
    a, b, c, d = M
    return (a, c, b, d)


def diag1(s: int) -> Mat:
    """diag(1, s)：从纸面背面阅读时，平面基向量的等效变换。"""
    return (1, 0, 0, s)


@dataclass
class FoldStep:
    axis: str            # 'V' 垂直折线（左右折），'H' 水平折线（上下折）
    k: int               # 折线在当前平面网格坐标中的位置（面板中心为整数坐标）
    toward: bool         # True=折向下方(压入静止侧之下)，False=折向上方(翻到静止侧之上)
    name: str = ""


@dataclass
class Panel:
    pid: int
    gx: int              # 平纸网格列（印版位置，永不改变）
    gy: int              # 平纸网格行
    px: int              # 折叠后的当前平面坐标
    py: int
    M: Mat = (1, 0, 0, 1)
    s: int = 1           # 面朝向：+1 原正面朝外，-1 已翻转
    z: int = 0           # 叠堆层级，越大越靠上


@dataclass
class ImposedPage:
    """一个页码在印版上的落位结果。"""
    local_page: int          # 书帖内局部页码 1..P
    book_page: Optional[int] # 全书页码（由上层 planner 填，None=空白页）
    gx: int                  # 平纸网格列
    gy: int                  # 平纸网格行
    side: int                # +1 正面印版，-1 反面印版
    rotation: int            # 印版上字头旋转角（度）
    creep_dx: float = 0.0    # 爬移补偿 x 方向位移（毫米，正值向咬口/外侧）
    creep_dy: float = 0.0


@dataclass
class SignatureImposition:
    folds: int
    grid_w: int
    grid_h: int
    fold_steps: List[FoldStep]
    pages: List[ImposedPage]
    front_view: List[List[Optional[ImposedPage]]]   # 正面印版视图（行优先，gy 从上到下）
    back_view: List[List[Optional[ImposedPage]]]    # 反面印版视图（已做左右镜像）
    fold_log: List[str] = field(default_factory=list)
    snapshots: List[List[dict]] = field(default_factory=list)   # 逐折几何快照
    fold_axes: List[dict] = field(default_factory=list)         # 每折折线位置（动画用）


# ---------------------------------------------------------------------------
# 折法方案
# ---------------------------------------------------------------------------

def build_fold_plan(folds: int, method: str) -> Tuple[int, int, List[FoldStep]]:
    """
    根据折数与折法生成折轴序列。
    返回 (网格宽 W, 网格高 H, 折步列表)。面板总数 W*H = 2^folds。

    method:
      right_angle        垂直交叉折（默认）：折轴 V/H 交替，全部“折上”(away)
      parallel_accordion 平行风琴折：全 V 轴，折向交替
      parallel_roll      平行包心折（卷心折）：全 V 轴，折向一致折上
    """
    n = folds
    if method == "right_angle":
        nv = (n + 1) // 2       # V、H 交替且 V 打头
        nh = n // 2
        W, H = 2 ** nv, 2 ** nh
        steps: List[FoldStep] = []
        v_count = h_count = 0
        for i in range(n):
            if i % 2 == 0:     # 垂直折
                v_count += 1
                # 面板中心为半整数坐标，折线在面板边界（整数）
                k = W // (2 ** v_count)
                steps.append(FoldStep('V', k, False, f"第{i + 1}折 垂直交叉折(左右折) k={k}"))
            else:              # 水平折
                h_count += 1
                k = H // (2 ** h_count)
                steps.append(FoldStep('H', k, False, f"第{i + 1}折 垂直交叉折(上下折) k={k}"))
        return W, H, steps

    if method in ("parallel_accordion", "parallel_roll"):
        W, H = 2 ** n, 1
        steps = []
        for i in range(n):
            k = W // (2 ** (i + 1))
            if method == "parallel_roll":
                toward = False                       # 包心：同向折上
                nm = "包心折"
            else:
                toward = (i % 2 == 1)                # 风琴：正反交替
                nm = "风琴折"
            steps.append(FoldStep('V', k, toward, f"第{i + 1}折 平行{nm} k={k}"))
        return W, H, steps

    raise ValueError(f"未知折法: {method}")


# ---------------------------------------------------------------------------
# 逐折几何模拟
# ---------------------------------------------------------------------------

def _apply_fold(panels: List[Panel], step: FoldStep) -> None:
    """
    对当前所有面板执行一折。
    面板中心使用半整数坐标（i+0.5），折线 k 在面板边界（整数），
    因此坐标严格落在折线一侧，不存在面板中心压线的歧义。
    """
    if step.axis == 'V':
        moving = [p for p in panels if p.px > step.k]
        R = (-1, 0, 0, 1)                       # 关于竖直线 x=k 的反射
        for p in moving:
            p.px = 2 * step.k - p.px
            p.M = mmul(R, p.M)
            p.s = -p.s
    else:
        moving = [p for p in panels if p.py > step.k]
        R = (1, 0, 0, -1)                       # 关于水平线 y=k 的反射
        for p in moving:
            p.py = 2 * step.k - p.py
            p.M = mmul(R, p.M)
            p.s = -p.s

    moving_ids = {id(p) for p in moving}
    movers = sorted((p for p in panels if id(p) in moving_ids), key=lambda q: q.z)
    still = sorted((p for p in panels if id(p) not in moving_ids), key=lambda q: q.z)
    flipped = list(reversed(movers))           # 翻转后叠堆内部顺序反转
    # 折上(away)：运动叠堆落到静止叠堆上方；折下(toward)：垫到下方
    new_order = still + flipped if not step.toward else flipped + still
    for idx, p in enumerate(new_order):
        p.z = idx


def _slot_rotation(panel: Panel, slot_side: int) -> int:
    """
    计算某面板某一印刷面（slot_side=+1 纸正面 / -1 纸反面）在平纸印版上的字头角。

    阅读该面时的平面等效变换 E_s = diag(1,s)·M，可印刷的正向阅读面满足
    det(E_s)=+1，即 s*=det(M)，其旋转 R(θ*) = E_{s*}^T。
    反面槽（slot_side=-1）与正向面相差一次翻面，字头再转 180°。
    单竖折实测：页1/2 正立 0°，页3/4 倒头 180°，符合头对头自翻版。
    """
    detM = panel.M[0] * panel.M[3] - panel.M[1] * panel.M[2]
    theta_star = rot_angle(transpose(mmul(diag1(detM), panel.M)))
    if slot_side == detM:
        return theta_star
    return (theta_star + 180) % 360


def simulate_folds(folds: int, method: str):
    """
    执行逐折模拟，返回 (W, H, steps, panels, snapshots)。
    snapshots[i] 是第 i 折完成后所有面板的几何状态（供前端 3D 折叠动画与核对）。
    """
    W, H, steps = build_fold_plan(folds, method)
    panels: List[Panel] = []
    pid = 0
    for gy in range(H):
        for gx in range(W):
            # 面板中心取半整数坐标，折线在整数边界
            panels.append(Panel(pid, gx, gy, gx + 0.5, gy + 0.5, z=pid))
            pid += 1

    snapshots: List[List[dict]] = []
    for st in steps:
        _apply_fold(panels, st)
        snapshots.append([{
            "pid": p.pid, "gx": p.gx, "gy": p.gy,
            "px": p.px, "py": p.py, "s": p.s, "z": p.z,
            "M": list(p.M),
        } for p in panels])
    return W, H, steps, panels, snapshots


def impose_signature(folds: int, method: str = "right_angle",
                     creep_inner_index: int = 0,
                     creep_per_sig: float = 0.0,
                     spine_side: str = "left") -> SignatureImposition:
    """
    对单个书帖执行完整折页模拟并落页码。

    creep_inner_index: 该帖相对最外帖的嵌套深度（0=最外帖），用于骑马订爬移
    creep_per_sig:     每向内一帖的爬移补偿量（毫米）
    spine_side:        书脊所在侧（left/right），决定爬移方向
    """
    W, H, steps, panels, snapshots = simulate_folds(folds, method)

    log: List[str] = [f"平纸网格 {W}×{H}，共 {W * H} 个成品版面，{folds} 折成帖"]
    log += [st.name for st in steps]

    # 叠堆自下而上排序；折上约定最上方叶片承载封面（局部第 1 页）
    bottom_to_top = sorted(panels, key=lambda p: p.z)
    P = W * H

    pages: List[ImposedPage] = []
    # 外叶→内叶 = 叠堆自上而下。每个叶片两面：
    #   奇数页（右页/正面阅读面）固定落在纸张原正面槽 side=+1
    #   偶数页（左页）固定落在纸张反面槽 side=-1
    # 这是印刷落版铁律，与该叶片折叠后的瞬时朝向无关。
    for leaf_idx, panel in enumerate(reversed(bottom_to_top)):
        for local, side in ((2 * leaf_idx + 1, 1), (2 * leaf_idx + 2, -1)):
            theta = _slot_rotation(panel, side)
            dx = 0.0
            if creep_per_sig and creep_inner_index:
                shift = creep_per_sig * creep_inner_index
                # 爬移：内帖整体向书脊方向平移
                dx = -shift if spine_side == "left" else shift
            pages.append(ImposedPage(
                local_page=local, book_page=None,
                gx=panel.gx, gy=panel.gy, side=side,
                rotation=theta, creep_dx=dx))

    by_front = {(p.gx, p.gy): p for p in pages if p.side == 1}
    by_back = {(p.gx, p.gy): p for p in pages if p.side == -1}

    front_view = [[by_front.get((gx, gy)) for gx in range(W)] for gy in range(H)]
    # 反面印版从纸背看，左右镜像；字头旋转角保持平纸实际角度
    back_view = [[by_back.get((W - 1 - gx, gy)) for gx in range(W)] for gy in range(H)]

    return SignatureImposition(
        folds=folds, grid_w=W, grid_h=H, fold_steps=steps,
        pages=pages, front_view=front_view, back_view=back_view, fold_log=log,
        snapshots=snapshots,
        fold_axes=[{"axis": st.axis, "k": st.k, "toward": st.toward, "name": st.name}
                   for st in steps])
