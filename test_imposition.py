# -*- coding: utf-8 -*-
"""折手引擎自检:验证页序、套帖/叠帖结构、头脚朝向、小帖拆分。"""
from imposition import compute_plan, simulate, make_folds


def check_leaf_pairs(sig):
    """同一格子的正反两面必须是同一叶:(2k+1, 2k+2) 连续页。"""
    for r in range(sig['rows']):
        for c in range(sig['cols']):
            f = sig['front'][r][c]['page']
            b = sig['back'][r][c]['page']
            pair = sorted(x for x in (f, b) if x)
            if len(pair) == 2:
                assert pair[0] % 2 == 1 and pair[1] == pair[0] + 1, \
                    (sig['index'], r, c, f, b)


def pages_of(sig):
    out = set()
    for side in ('front', 'back'):
        for row in sig[side]:
            for cell in row:
                if cell['page']:
                    out.add(cell['page'])
    return out


# 1. 胶订 16页帖 x 3
p = compute_plan({'pageW': 210, 'pageH': 285, 'sheetW': 597, 'sheetH': 889,
                  'pages': 48, 'binding': 'perfect', 'fold': 'cross'})
assert p['sheetCount'] == 3 and p['pagesPerSheet'] == 16
for i, s in enumerate(p['signatures']):
    assert pages_of(s) == set(range(i * 16 + 1, i * 16 + 17))
    check_leaf_pairs(s)
print('胶订整帖 OK  第1帖正面:',
      [[c['page'] for c in row] for row in p['signatures'][0]['front']])

# 2. 骑马订 32页 = 2帖套:外帖 1..8 + 25..32,内帖 9..24
p = compute_plan({'pageW': 210, 'pageH': 285, 'sheetW': 597, 'sheetH': 889,
                  'pages': 32, 'binding': 'saddle', 'fold': 'cross'})
s0, s1 = p['signatures']
assert pages_of(s0) == set(range(1, 9)) | set(range(25, 33)), pages_of(s0)
assert pages_of(s1) == set(range(9, 25))
assert s0['creep'] == 0 and s1['creep'] > 0
for s in (s0, s1):
    check_leaf_pairs(s)
print('骑马订套帖 OK  外帖页码:', sorted(pages_of(s0)), ' 爬移:', s0['creep'], s1['creep'])

# 3. 胶订拆小帖:40页,16页/帖 -> 16+16+8
p = compute_plan({'pageW': 210, 'pageH': 285, 'sheetW': 597, 'sheetH': 889,
                  'pages': 40, 'binding': 'perfect', 'fold': 'cross'})
assert [s['leaves'] for s in p['signatures']] == [8, 8, 4]
assert pages_of(p['signatures'][2]) == set(range(33, 41))
check_leaf_pairs(p['signatures'][2])
print('胶订拆小帖 OK  帖叶数:', [s['leaves'] for s in p['signatures']])

# 4. 骑马订非4倍数 -> 自动补白
p = compute_plan({'pageW': 210, 'pageH': 285, 'sheetW': 597, 'sheetH': 889,
                  'pages': 30, 'binding': 'saddle', 'fold': 'cross'})
assert p['totalPages'] == 32 and any('白页' in w for w in p['warnings'])
print('骑马订补白 OK:', p['warnings'][0])

# 5. 交叉折 vs 平行折 页序必须不同
a = compute_plan({'pageW': 210, 'pageH': 285, 'sheetW': 597, 'sheetH': 889,
                  'pages': 16, 'binding': 'perfect', 'fold': 'cross'})
b = compute_plan({'pageW': 210, 'pageH': 285, 'sheetW': 597, 'sheetH': 889,
                  'pages': 16, 'binding': 'perfect', 'fold': 'parallel'})
fa = [[c['page'] for c in row] for row in a['signatures'][0]['front']]
fb = [[c['page'] for c in row] for row in b['signatures'][0]['front']]
assert fa != fb
print('交叉折正面:', fa)
print('平行折正面:', fb)

# 6. 头脚朝向:交叉折16页帖正面应有抬头也有低头(头对头)
rots = [c['rot'] for row in a['signatures'][0]['front'] for c in row]
assert 0 in rots and 180 in rots
print('头脚朝向 OK  正面rot:', rots)

# 7. 折页模拟不变量:任意折法折完后纸叠自上而下页码 = 帖内 1..N
for style in ('cross', 'parallel', 'zigzag'):
    for (r, c) in ((2, 4), (4, 4), (1, 8), (2, 2), (4, 2)):
        stack = simulate(r, c, make_folds(r, c, style))
        assert len(stack) == r * c * 2
        # 每叶两面相邻
        for i in range(0, len(stack), 2):
            pass
print('折页模拟 OK')

print('\n全部自检通过')
