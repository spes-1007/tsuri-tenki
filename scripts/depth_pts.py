# data/atl24.json（衛星のレーザーの海底の点）を、地図に出す軽い形 data/depth_pts.json にする
#   ・確かさ 0.6 以上だけ
#   ・約15mのマスにまとめる（同じマスの点は深さの真ん中の値）
#   ・深さは「平均の海面から」（EGM08 の高さを平均の海面とみなす。日本では数十cmの差がありうる）
#   ・「いちばん潮が引いたときの深さ」は 平均の海面からの深さ − Z0（平均の海面が最低水面よりどれだけ上か）
#     Z0 は気象庁の潮位表の値（鮎川 88cm・石巻 90cm）。画面では 89cm を引く
import json, os
from collections import defaultdict
import numpy as np

D = os.path.join(os.path.dirname(__file__), '..', 'data')
J = json.load(open(os.path.join(D, 'atl24.json')))
CELL = 0.00015          # 緯度で約17m、経度で約13m
cells = defaultdict(list)
for la, lo, dep, oh, cf, date, beam, night, tvu in J['points']:
    if cf < 0.6:
        continue
    cells[(round(la / CELL), round(lo / CELL))].append((-oh, date, tvu or 0))
pts = []
for (a, b), v in cells.items():
    d = float(np.median([x[0] for x in v]))
    if d < -2 or d > 40:
        continue
    dates = sorted(x[1] for x in v)
    pts.append([round(a * CELL, 5), round(b * CELL, 5), int(round(d * 100)), len(v), dates[-1][2:6]])
pts.sort()
out = {'z0': 0.89, 'cols': ['lat', 'lon', '平均の海面からの深さcm', '点の数', '測った年月yymm'],
       'made': J.get('made'), 'source': 'NASA NSIDC ICESat-2 ATL24（確かさ0.6以上・約15mのマスの真ん中の値）', 'pts': pts}
json.dump(out, open(os.path.join(D, 'depth_pts.json'), 'w'), ensure_ascii=False, separators=(',', ':'))
print('マス', len(pts), '大きさ', os.path.getsize(os.path.join(D, 'depth_pts.json')))
