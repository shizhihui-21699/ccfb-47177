# -*- coding: utf-8 -*-
"""
书刊拼版折手计算引擎
====================
核心思路:把"折页"过程在内存里模拟一遍。
一张纸正反面各划分为 rows x cols 个页面格,每个格子有正反两个面板(panel)。
每折一次,被折动的一半绕折线翻转:面板正反面互换、绕水平轴折时头脚旋转180°,
叠放次序倒序后压到静止半边的上面。全部折完后,纸叠自上而下就是
帖内页序 1,2,3,...,N。据此反推每个格子正反面应排哪一页、头朝哪边。

骑马订(套帖):各帖互相套入,外帖的书帖页分布在书的首尾两端 -> 页码嵌套。
胶订(叠帖):各帖依次叠放,页码按帖顺序顺延。
"""

from math import ceil


# ---------------------------------------------------------------- 折页模拟

def _flip(panel, axis):
    """面板被折线翻转一次:正反面互换;水平折(H)时头脚再转180°。"""
    p = dict(panel)
    p['side'] ^= 1
    if axis == 'H':
        p['rot'] = (p['rot'] + 180) % 360
    return p


def simulate(rows, cols, folds):
    """
    对 rows x cols 的纸面按 folds 依次折页。
    folds: [(axis, move), ...]  axis: 'V'竖折(沿竖直线,左右合) / 'H'横折
           move: 'L'右半折向左 / 'R'左半折向右 / 'U'下半折向上 / 'D'上半折向下
    返回最终纸叠(列表,自上而下),元素为 {side,r,c,rot}。
    """
    grid = [[[
        {'side': 0, 'r': r, 'c': c, 'rot': 0},
        {'side': 1, 'r': r, 'c': c, 'rot': 0},
    ] for c in range(cols)] for r in range(rows)]
    R, C = rows, cols
    for axis, move in folds:
        if axis == 'V':
            assert C % 2 == 0 and C > 1
            h = C // 2
            ng = [[None] * h for _ in range(R)]
            for r in range(R):
                for c2 in range(h):
                    if move == 'L':      # 右半折到左半上
                        stay, mov = grid[r][c2], grid[r][C - 1 - c2]
                    else:                # 左半折到右半上
                        stay, mov = grid[r][h + c2], grid[r][h - 1 - c2]
                    ng[r][c2] = [_flip(p, axis) for p in reversed(mov)] + stay
            grid, C = ng, h
        else:
            assert R % 2 == 0 and R > 1
            h = R // 2
            ng = [[None] * C for _ in range(h)]
            for r2 in range(h):
                for c in range(C):
                    if move == 'U':      # 下半折到上半上
                        stay, mov = grid[r2][c], grid[R - 1 - r2][c]
                    else:                # 上半折到下半上
                        stay, mov = grid[h + r2][c], grid[h - 1 - r2][c]
                    ng[r2][c] = [_flip(p, axis) for p in reversed(mov)] + stay
            grid, R = ng, h
    assert R == 1 and C == 1
    return grid[0][0]


# ---------------------------------------------------------------- 折法生成

def make_folds(rows, cols, style='cross'):
    """
    生成折法序列。
    cross   : 垂直交叉折,相邻两折互相垂直(书刊正文最常用)
    parallel: 平行折(包心折),同一方向连续折,再折另一方向
    zigzag  : 平行折(风琴折),同一方向来回折
    """
    folds = []
    r, c = rows, cols
    if style == 'cross':
        pref = 'V' if c >= r else 'H'
        while r > 1 or c > 1:
            if pref == 'V' and c > 1:
                folds.append(['V', 'L']); c //= 2
            elif pref == 'H' and r > 1:
                folds.append(['H', 'U']); r //= 2
            elif c > 1:
                folds.append(['V', 'L']); c //= 2
            else:
                folds.append(['H', 'U']); r //= 2
            pref = 'H' if pref == 'V' else 'V'
    else:
        zig = (style == 'zigzag')
        i = 0
        while c > 1:
            folds.append(['V', ('L' if (not zig or i % 2 == 0) else 'R')]); c //= 2; i += 1
        i = 0
        while r > 1:
            folds.append(['H', ('U' if (not zig or i % 2 == 0) else 'D')]); r //= 2; i += 1
    return folds


def subgrid(rows, cols, leaves):
    """小帖用的裁小张网格:从整纸网格逐次对半裁,直到格数=帖叶数。"""
    r, c = rows, cols
    while r * c > leaves:
        if c >= r and c > 1:
            c //= 2
        elif r > 1:
            r //= 2
        else:
            c //= 2
    return r, c


# ---------------------------------------------------------------- 帖的拆分

def _p2_floor(n):
    p = 1
    while p * 2 <= n:
        p *= 2
    return p


def plan_sheets(total_pages, leaves_full, binding, warnings):
    """
    把全书拆成若干帖,返回各帖叶数列表。
    骑马订:总页数凑成4的倍数(不足补白页),大帖在外、小帖套内。
    胶订  :整帖在前,余页拆成 8页/4页 等小帖放最后;单页给出警示。
    """
    sheets = []
    if binding == 'saddle':
        if total_pages % 4 != 0:
            padded = total_pages + (4 - total_pages % 4)
            warnings.append('骑马订总页数须为4的倍数,已自动补 %d 个白页(第 %d~%d 页)'
                            % (padded - total_pages, total_pages + 1, padded))
            total_pages = padded
        rem = total_pages // 2
        while rem > 0:
            s = min(leaves_full, _p2_floor(rem))
            sheets.append(s)
            rem -= s
    else:
        leaves = ceil(total_pages / 2)
        full, rem = divmod(leaves, leaves_full)
        sheets = [leaves_full] * full
        while rem > 0:
            s = _p2_floor(rem)
            if s < 2:
                warnings.append('余出 1 个单页(2面),无法成帖折页,'
                                '建议调整页数为4的倍数,或按单页插页/对裱处理')
                sheets.append(1)
                rem -= 1
            else:
                sheets.append(s)
                rem -= s
        if any(s < leaves_full for s in sheets):
            warnings.append('页数不是整帖倍数,已在书末拆出小帖(%s)'
                            % '、'.join('%d页帖' % (s * 2) for s in sheets if s < leaves_full))
    return sheets, total_pages


def saddle_leaf_map(sheets):
    """套帖:第 j 帖(自外向内)的书叶在全书中的位置——前一半占书首,后一半占书尾。"""
    L = sum(sheets)
    maps, lo, hi = [], 0, L
    for C in sheets:
        h = C // 2
        head = list(range(lo, lo + h)); lo += h
        tail = list(range(hi - (C - h), hi)); hi -= (C - h)
        maps.append(head + tail)
    return maps


def perfect_leaf_map(sheets):
    """叠帖:各帖书叶顺序顺延。"""
    maps, off = [], 0
    for C in sheets:
        maps.append(list(range(off, off + C)))
        off += C
    return maps


# ---------------------------------------------------------------- 主入口

def compute_plan(cfg):
    page_w = float(cfg['pageW']); page_h = float(cfg['pageH'])
    sheet_w = float(cfg['sheetW']); sheet_h = float(cfg['sheetH'])
    pages = int(cfg['pages'])
    binding = cfg['binding']                    # 'saddle' | 'perfect'
    style = cfg.get('fold', 'cross')            # 'cross' | 'parallel' | 'zigzag'
    thick = float(cfg.get('paperThickness', 0.10))   # 纸张厚度 mm
    orient = cfg.get('orient', 'auto')

    warnings = []

    # ---- 页面在纸上的排列(行x列须为2的幂,折页机才能对折) ----
    def fit(pw, ph):
        cols = _p2_floor(max(1, int(sheet_w // pw)))
        rows = _p2_floor(max(1, int(sheet_h // ph)))
        waste_w = sheet_w - cols * pw
        waste_h = sheet_h - rows * ph
        return rows, cols, waste_w, waste_h

    cands = {}
    if orient in ('auto', 'normal'):
        cands['normal'] = fit(page_w, page_h)
    if orient in ('auto', 'rotated'):
        cands['rotated'] = fit(page_h, page_w)
    best = max(cands, key=lambda k: cands[k][0] * cands[k][1])
    rows, cols, waste_w, waste_h = cands[best]
    cell_w, cell_h = (page_w, page_h) if best == 'normal' else (page_h, page_w)
    rotated = (best == 'rotated')

    if rows * cols < 2:
        raise ValueError('上机纸只能摆下 1 个成品页,无法折页成帖,请换大纸或开小开本')
    if waste_w > 1 or waste_h > 1:
        warnings.append('纸边余量:横向 %.1f mm、纵向 %.1f mm(含咬口/拖梢/裁切余量)'
                        % (waste_w, waste_h))
    if waste_w < 8:
        warnings.append('横向余纸边仅 %.1f mm,注意咬口(一般需 8~12 mm)是否足够' % waste_w)

    leaves_full = rows * cols                 # 整帖叶数 = 每面页数
    pages_per_sheet = leaves_full * 2

    # ---- 拆帖 ----
    sheets, padded_pages = plan_sheets(pages, leaves_full, binding, warnings)
    leaf_maps = saddle_leaf_map(sheets) if binding == 'saddle' else perfect_leaf_map(sheets)

    # ---- 逐帖排布 ----
    signatures = []
    for idx, leaves in enumerate(sheets):
        gr, gc = subgrid(rows, cols, leaves)
        folds = make_folds(gr, gc, style)
        stack = simulate(gr, gc, folds)

        front = [[None] * gc for _ in range(gr)]
        back = [[None] * gc for _ in range(gr)]
        for i, p in enumerate(stack):
            leaf_local = i // 2               # 帖内第几叶
            g = leaf_maps[idx][leaf_local]    # 全书第几叶(0起)
            page = g * 2 + 1 + (i % 2)        # 叶面=奇,叶背=偶
            cell = {'page': page if page <= padded_pages else None,
                    'rot': p['rot']}
            (front if p['side'] == 0 else back)[p['r']][p['c']] = cell

        creep = 0.0
        if binding == 'saddle':
            # 爬移:每往内一帖,页面内容向订口方向补偿 2×纸厚
            creep = round(idx * 2 * thick, 3)

        signatures.append({
            'index': idx + 1,
            'leaves': leaves,
            'pages': leaves * 2,
            'rows': gr, 'cols': gc,
            'folds': folds,
            'creep': creep,
            'front': front,
            'back': back,
        })

    return {
        'binding': binding,
        'foldStyle': style,
        'rows': rows, 'cols': cols,
        'cellW': cell_w, 'cellH': cell_h,
        'rotated': rotated,
        'pagesPerSheet': pages_per_sheet,
        'totalPages': padded_pages,
        'inputPages': pages,
        'sheetCount': len(signatures),
        'signatures': signatures,
        'warnings': warnings,
        'creepNote': ('爬移补偿:自外向内每帖递增 2×纸厚(%.3f mm),'
                      '版面内容向订口方向平移' % (2 * thick)) if binding == 'saddle' else '',
    }
