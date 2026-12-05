"""折手几何仿真核心.

把一张大纸抽象为 nx × ny 的网格, 每个网格正反面各对应一个页码面.
每折一次, 活动半幅沿折痕做 180° 翻转: 平面镜像 + 法线反向.
折完后每个格仍带着:

* 它在平面大纸上的原始位置 ``(col, row)`` 与累计反射标记 ``(sx, sy)``;
* 折后书帖内的层叠序号 ``layer``;
* 折后书帖坐标系下两个方向基 ``u, v`` 与法线 ``n``.

页码与头脚朝向不手工硬编码, 而是由物理不变量推出:

1. 整帖经过一次整体刚体摆放后, 所有页面的页头方向必须一致;
2. 奇数页 (右页) 与偶数页 (左页) 的"页面向右"方向必须相反,
   且相邻两页的页头方向相同 —— 这是翻开书时左右页的几何关系.

枚举 8 种整体摆放姿态, 能同时满足这两条的折法序列即为合法折手.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
from typing import Optional


# ---------------------------------------------------------------------------
# 基础类型
# ---------------------------------------------------------------------------

class Axis(str, Enum):
    """折痕方向. VERTICAL 为竖直折痕(左右折), HORIZONTAL 为水平折痕(上下折)."""

    VERTICAL = "vertical"
    HORIZONTAL = "horizontal"


@dataclass(frozen=True)
class Frame:
    """一个页面在书帖坐标系下的朝向 (3D 基向量, 均为单位轴向向量).

    ``u`` 为"页面向右", ``v`` 为"页头方向", ``n`` 为页面法线.
    三者构成右手正交基: u × v = n.
    """

    u: tuple[int, int, int]
    v: tuple[int, int, int]
    n: tuple[int, int, int]

    def rotate_about_crease(self, axis: "Axis") -> "Frame":
        """绕折痕轴翻转 180° (真旋转, 行列式 +1).

        竖直折痕 = 绕 y 轴: (x, y, z) -> (-x, y, -z);
        水平折痕 = 绕 x 轴: (x, y, z) -> (x, -y, -z).
        """
        if axis is Axis.VERTICAL:
            def r(vec):
                return (-vec[0], vec[1], -vec[2])
        else:
            def r(vec):
                return (vec[0], -vec[1], -vec[2])
        return Frame(u=r(self.u), v=r(self.v), n=r(self.n))


@dataclass
class Face:
    """单个页码面 (一个网格的正面或反面)."""

    frame: Frame                       # 折后书帖坐标系内的朝向
    flat_s: tuple[int, int]            # 平面上"页面向右"方向 (含累计反射)
    flat_h: tuple[int, int]            # 平面上"页面向头"方向 (含累计反射)


@dataclass
class Cell:
    """平面大纸上的一个网格. 一张纸有 nx*ny 个格, 每格正反两个面."""

    col: int
    row: int
    # 折后状态
    layer: int = 0                     # 层叠序号, 0 在最底
    front: Optional[Face] = None
    back: Optional[Face] = None
    # 每一步折叠时该格是否属于活动半幅 (供前端动画使用)
    moved_at_steps: list[bool] = field(default_factory=list)
    # 与该格通过折缝 (而非堆叠) 相连的其他格 id; 折缝相邻层不做接触面检查
    crease_neighbors: set = field(default_factory=set)


@dataclass(frozen=True)
class FoldStep:
    """一道折手.

    axis      : 折痕方向
    moving    : 活动半幅. VERTICAL 折时 "left"/"right";
                HORIZONTAL 折时 "top"/"bottom".
    direction : 活动半幅折完后落在固定半幅的 "over"(上) 还是 "under"(下).
    """

    axis: Axis
    moving: str
    direction: str  # "over" / "under"

    @property
    def index(self) -> int:
        return 0 if self.axis is Axis.VERTICAL else 1


# ---------------------------------------------------------------------------
# 折手预设 (轴序列; moving/direction 由校验器标定后在 presets 中锁定)
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class FoldScheme:
    """一种折法方案."""

    name: str
    chinese_name: str
    nx: int
    ny: int
    steps: tuple[FoldStep, ...]
    pages: int                         # = 2 * nx * ny
    # 整帖刚体摆放: 3×3 立方体旋转矩阵 (行列式 +1)
    orient: tuple = ((1, 0, 0), (0, 1, 0), (0, 0, 1))


def right_angle_axes(folds: int) -> list[Axis]:
    """垂直交叉折的轴序列: 横竖交替, 首折为竖直折 (左右折)."""
    return [Axis.VERTICAL if i % 2 == 0 else Axis.HORIZONTAL for i in range(folds)]


def parallel_axes(folds: int) -> list[Axis]:
    """平行折的轴序列: 全部为竖直平行折."""
    return [Axis.VERTICAL] * folds


# ---------------------------------------------------------------------------
# 单步折叠模拟
# ---------------------------------------------------------------------------

def _reflect_vec(v: tuple[int, int], sx: int, sy: int) -> tuple[int, int]:
    return (v[0] * sx, v[1] * sy)


def _apply_fold(cells: list[Cell], nx: int, ny: int, step: FoldStep, step_no: int) -> None:
    """单道折的干净实现 (与 _apply_fold 等价, 供正式流程使用)."""
    if step.axis is Axis.VERTICAL:
        crease = nx // 2
        if step.moving == "left":
            moved_ids = {id(c) for c in cells if c.col < crease}
        else:
            moved_ids = {id(c) for c in cells if c.col >= crease}
        sx, sy = -1, 1
        # 折缝两侧相邻格配对: col = crease-1-k 与 col = crease+k (同行)
        crease_pairs = [
            (c, o)
            for k in range(min(crease, nx - crease))
            for c in cells if c.col == crease - 1 - k
            for o in cells if o.col == crease + k and o.row == c.row
        ]
    else:
        crease = ny // 2
        if step.moving == "top":
            moved_ids = {id(c) for c in cells if c.row < crease}
        else:
            moved_ids = {id(c) for c in cells if c.row >= crease}
        sx, sy = 1, -1
        crease_pairs = [
            (c, o)
            for k in range(min(crease, ny - crease))
            for c in cells if c.row == crease - 1 - k
            for o in cells if o.row == crease + k and o.col == c.col
        ]
    for c, o in crease_pairs:
        c.crease_neighbors.add(id(o))
        o.crease_neighbors.add(id(c))

    moving_layers = sorted(c.layer for c in cells if id(c) in moved_ids)
    stationary_layers = sorted(c.layer for c in cells if id(c) not in moved_ids)
    k = len(moving_layers)
    moving_new: dict[int, int] = {}
    if step.direction == "over":
        base = max(stationary_layers) + 1
        for rank, layer in enumerate(moving_layers):
            moving_new[layer] = base + (k - 1 - rank)
    else:
        base = min(stationary_layers) - 1
        for rank, layer in enumerate(moving_layers):
            moving_new[layer] = base - (k - 1 - rank)

    for c in cells:
        is_moved = id(c) in moved_ids
        c.moved_at_steps.append(is_moved)
        if is_moved:
            c.layer = moving_new[c.layer]
            c.front.frame = c.front.frame.rotate_about_crease(step.axis)
            c.back.frame = c.back.frame.rotate_about_crease(step.axis)
            c.front.flat_s = _reflect_vec(c.front.flat_s, sx, sy)
            c.front.flat_h = _reflect_vec(c.front.flat_h, sx, sy)
            c.back.flat_s = _reflect_vec(c.back.flat_s, sx, sy)
            c.back.flat_h = _reflect_vec(c.back.flat_h, sx, sy)


# ---------------------------------------------------------------------------
# 整帖模拟 + 阅读不变量校验
# ---------------------------------------------------------------------------

def _initial_cells(nx: int, ny: int) -> list[Cell]:
    """生成初始网格.

    正面 (印刷 A 面, 法线 +z): u=+x, v=+y.
    反面 (印刷 B 面, 法线 -z): 从纸背看 u=-x, v=+y,
    两面都满足右手系 u×v=n.
    屏幕空间基: 屏幕右 = u×n, 屏幕头 = v×n.
    """
    cells: list[Cell] = []
    for row in range(ny):
        for col in range(nx):
            front = Face(frame=Frame((1, 0, 0), (0, 1, 0), (0, 0, 1)),
                         flat_s=(1, 0), flat_h=(0, 1))
            back = Face(frame=Frame((-1, 0, 0), (0, 1, 0), (0, 0, -1)),
                        flat_s=(-1, 0), flat_h=(0, 1))
            cells.append(Cell(col=col, row=row, layer=row * nx + col, front=front, back=back))
    return cells


# 立方体旋转群 (24 个行列式 +1 的 3×3 有符号置换矩阵),
# 即整帖在三维空间里所有可能的刚体摆放姿态.
def _cube_rotations() -> list[tuple[tuple[int, ...], tuple[int, ...], tuple[int, ...]]]:
    rots = []
    import itertools
    for perm in itertools.permutations(range(3)):
        for signs in itertools.product((1, -1), repeat=3):
            mat = [[0, 0, 0], [0, 0, 0], [0, 0, 0]]
            for row in range(3):
                mat[row][perm[row]] = signs[row]
            det = (
                mat[0][0] * (mat[1][1] * mat[2][2] - mat[1][2] * mat[2][1])
                - mat[0][1] * (mat[1][0] * mat[2][2] - mat[1][2] * mat[2][0])
                + mat[0][2] * (mat[1][0] * mat[2][1] - mat[1][1] * mat[2][0])
            )
            if det == 1:
                rots.append((tuple(mat[0]), tuple(mat[1]), tuple(mat[2])))
    return rots


_CUBE_ROTATIONS = _cube_rotations()


def _apply_rot(mat, vec: tuple[int, int, int]) -> tuple[int, int, int]:
    return (
        sum(mat[0][j] * vec[j] for j in range(3)),
        sum(mat[1][j] * vec[j] for j in range(3)),
        sum(mat[2][j] * vec[j] for j in range(3)),
    )


@dataclass
class FoldedSignature:
    """折好的一帖."""

    scheme: FoldScheme
    cells: list[Cell]                  # 按层序 (layer 0..S/2-1) 排好
    # 页码 -> (cell, side); side 为 "front"/"back"
    page_locations: dict[int, tuple[Cell, str]]
    reorient: tuple                    # 3×3 立方体旋转矩阵 (整帖刚体摆放)


def _reading_invariant(cells_sorted: list[Cell], mat) -> Optional[dict[int, tuple[Cell, str]]]:
    """整帖经旋转矩阵 mat 摆放后, 按物理规则标定页码并检查阅读不变量.

    自底向上每片书帖叶按层序编号: 第 k 个叶承载第 2k+1、2k+2 页.
    其中朝下法线 (-z) 面先露出, 为奇数页; 朝上法线 (+z) 面为偶数页.

    物理不变量:
    * 同叶两面局部 u 相反 (跨页左右相对), 各叶的奇/偶页 u 各自同向;
    * 相邻层接触面 (下层朝上面 与 上层朝下面) 的屏幕头 (v×n) 相等.
      交叉折会形成"头对头"的两个 v 组, 组内接触面 sh 相等,
      组间由折缝连接而非接触, 因此允许恰好两个相反的局部 v;
    * 全部 v 至多取两个相反方向 (倒头页会引入第三个方向).

    通过则返回页码 -> (cell, side) 映射, 否则返回 None.
    """
    page_locations: dict[int, tuple[Cell, str]] = {}
    v_set: set[tuple[int, int, int]] = set()
    # 每个 v 组 (折缝围成的接触叶组) 各自要求奇/偶页 u 一致且相反
    group_odd_u: dict[tuple[int, int, int], tuple[int, int, int]] = {}
    group_even_u: dict[tuple[int, int, int], tuple[int, int, int]] = {}
    placed_map: dict[int, dict[str, Frame]] = {}
    for leaf_index, cell in enumerate(cells_sorted):
        odd_page = 2 * leaf_index + 1
        even_page = odd_page + 1
        placed = {}
        for face, side in ((cell.front, "front"), (cell.back, "back")):
            fr = Frame(u=_apply_rot(mat, face.frame.u),
                       v=_apply_rot(mat, face.frame.v),
                       n=_apply_rot(mat, face.frame.n))
            placed[side] = fr
            v_set.add(fr.v)
        odd_side = next((s for s, fr in placed.items() if fr.n[2] < 0), None)
        even_side = next((s for s, fr in placed.items() if fr.n[2] > 0), None)
        if odd_side is None or even_side is None:
            return None
        ou, eu = placed[odd_side].u, placed[even_side].u
        if tuple(-x for x in ou) != eu:
            return None
        leaf_v = placed[odd_side].v
        if leaf_v not in group_odd_u:
            group_odd_u[leaf_v] = ou
            group_even_u[leaf_v] = eu
        elif ou != group_odd_u[leaf_v] or eu != group_even_u[leaf_v]:
            return None
        page_locations[odd_page] = (cell, odd_side)
        page_locations[even_page] = (cell, even_side)
        placed_map[id(cell)] = placed

    if len(v_set) > 2:
        return None
    if len(v_set) == 2:
        va, vb = tuple(v_set)
        if tuple(-x for x in va) != vb:
            return None

    for lower_cell, upper_cell in zip(cells_sorted, cells_sorted[1:]):
        if id(upper_cell) in lower_cell.crease_neighbors:
            continue  # 折缝相连的两层不接触, 局部 v 相反是"头对头"的正常现象
        lower = placed_map[id(lower_cell)]
        upper = placed_map[id(upper_cell)]
        lower_up = next(fr for fr in lower.values() if fr.n[2] > 0)
        upper_down = next(fr for fr in upper.values() if fr.n[2] < 0)
        # 堆叠接触的两页面对面, 屏幕头天然相反; 但印在纸上的局部页头 v 必须同向,
        # 否则一页正、一页倒.
        if lower_up.v != upper_down.v:
            return None

    if len(page_locations) != 2 * len(cells_sorted):
        return None
    return page_locations


def _find_reorientation(cells_sorted: list[Cell]):
    """在 24 种立方体旋转中找满足阅读不变量的摆放姿态, 返回 (矩阵, 页码映射)."""
    for mat in _CUBE_ROTATIONS:
        loc = _reading_invariant(cells_sorted, mat)
        if loc is not None:
            return mat, loc
    return None, None


def fold_signature(steps: list[FoldStep], nx: int, ny: int,
                   name: str, chinese_name: str) -> FoldedSignature:
    """按折手序列折出一帖, 并标定页码与整体摆放姿态.

    页码规则 (西式左订右翻书): 最底层那一页的朝下法线面为 p1 (封面),
    之后自底向上、正反交替编号; 最顶层朝上法线面为末页 (封底).
    """
    cells = _initial_cells(nx, ny)
    for i, step in enumerate(steps):
        _apply_fold(cells, nx, ny, step, i)

    cells.sort(key=lambda c: c.layer)
    total_pages = 2 * nx * ny

    reorient, page_locations = _find_reorientation(cells)
    if reorient is None:
        raise ValueError(
            f"折法 {name} 不满足阅读不变量: 存在页头反向或左右页方向错误, "
            "请检查 moving/direction 组合"
        )

    scheme = FoldScheme(
        name=name,
        chinese_name=chinese_name,
        nx=nx,
        ny=ny,
        steps=tuple(steps),
        pages=total_pages,
        orient=reorient,
    )
    return FoldedSignature(scheme=scheme, cells=cells,
                           page_locations=page_locations, reorient=reorient)


# ---------------------------------------------------------------------------
# 折叠动画关键帧: 与 _apply_fold 同一套坐标跟踪, 供前端 3D 插值
# ---------------------------------------------------------------------------

def build_animation_keyframes(steps: list[FoldStep], nx: int, ny: int) -> dict:
    """生成每道折的关键帧表.

    返回:
      grid: [nx, ny]
      steps: 每道折 {axis, moving, direction, crease}
      keyframes: 长度 = 折数+1; 每帧对每个格给出
        {col,row, moved(本折是否活动), axis, angle, crease_pos(像素比例折痕)}.
      前端按 (axis, angle, crease) 对活动格做绕折痕的 rotateX/rotateY 即可,
      无需自己推断镜像坐标.
    """
    # 跟踪每个格当前 (col,row), 与 _apply_fold 的判定保持同步
    pos = {(c, r): [c, r] for r in range(ny) for c in range(nx)}
    # 当前包在两个轴向上的格数; 竖折只让宽度减半, 横折只让高度减半, 互不影响
    cur_nx, cur_ny = nx, ny
    keyframes = [
        [{"col": c, "row": r, "moved": False} for r in range(ny) for c in range(nx)]
    ]
    step_meta = []

    for step in steps:
        if step.axis is Axis.VERTICAL:
            crease = cur_nx // 2
        else:
            crease = cur_ny // 2
        frame = []
        for r in range(ny):
            for c in range(nx):
                cc, rr = pos[(c, r)]
                if step.axis is Axis.VERTICAL:
                    moved = (cc < crease) if step.moving == "left" else (cc >= crease)
                else:
                    moved = (rr < crease) if step.moving == "top" else (rr >= crease)
                angle = 180 if (
                    (step.axis is Axis.VERTICAL and step.direction == "under")
                    or (step.axis is Axis.HORIZONTAL and step.direction == "over")
                ) else -180
                frame.append({
                    "col": c, "row": r,
                    "moved": moved,
                    "axis": step.axis.value,
                    "angle": angle,
                    "crease": crease,
                })
                if moved:
                    # 镜像到折痕另一侧, 与几何反射一致
                    if step.axis is Axis.VERTICAL:
                        pos[(c, r)][0] = 2 * crease - 1 - cc
                    else:
                        pos[(c, r)][1] = 2 * crease - 1 - rr
        keyframes.append(frame)
        step_meta.append({
            "axis": step.axis.value,
            "moving": step.moving,
            "direction": step.direction,
            "crease": crease,
        })
        # 折后该轴尺寸减半, 把镜像后超出新包范围的坐标归一化回 [0, new_size)
        if step.axis is Axis.VERTICAL:
            cur_nx //= 2
            for key in pos:
                pos[key][0] %= cur_nx
        else:
            cur_ny //= 2
            for key in pos:
                pos[key][1] %= cur_ny

    return {"grid": [nx, ny], "steps": step_meta, "keyframes": keyframes}


# ---------------------------------------------------------------------------
# 折法组合搜索: 对给定轴序列枚举 moving/direction, 找合法折手
# ---------------------------------------------------------------------------

_MOVING_BY_AXIS = {
    Axis.VERTICAL: ("left", "right"),
    Axis.HORIZONTAL: ("top", "bottom"),
}


def search_valid_scheme(axes: list[Axis], name: str, chinese_name: str) -> FoldScheme:
    """枚举每道折的活动半幅与 over/under, 返回第一个通过阅读不变量的方案."""
    nx = 2 ** sum(1 for a in axes if a is Axis.VERTICAL)
    ny = 2 ** sum(1 for a in axes if a is Axis.HORIZONTAL)

    def recurse(i: int, acc: list[FoldStep]) -> FoldScheme:
        if i == len(axes):
            try:
                sig = fold_signature(acc, nx, ny, name, chinese_name)
            except ValueError:
                return None  # type: ignore[return-value]
            return sig.scheme
        axis = axes[i]
        for moving in _MOVING_BY_AXIS[axis]:
            for direction in ("under", "over"):
                found = recurse(i + 1, acc + [FoldStep(axis, moving, direction)])
                if found is not None:
                    return found
        return None  # type: ignore[return-value]

    scheme = recurse(0, [])
    if scheme is None:
        raise ValueError(f"轴序列 {[a.value for a in axes]} 找不到合法折手组合")
    return scheme
