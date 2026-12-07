# 中別（浜）の一覧をページ用にまとめる（手元で動かす）。
# 材料：ページの最初の8か所、漁港（国土数値情報）、data/hama.json（e-Stat の町・字のうち海に面したもの）、
# 十三浜の中の浜（OpenStreetMap の漁港・橋・碑などの位置を海ぎわに寄せた目安）
import json, math, os, re
import numpy as np
from PIL import Image
HERE = os.path.dirname(__file__); D = os.path.join(HERE, '..', 'data')
html = open(os.path.join(HERE, '..', 'index.html'), encoding='utf-8').read()
meta = json.load(open(os.path.join(D, 'dem30.json'))); A = np.array(Image.open(os.path.join(D, 'dem30.png')).convert('L')); H, W = A.shape
km = lambda a, b: math.hypot((a['lat'] - b['lat']) * 111, (a['lon'] - b['lon']) * 87)

orig = []
for m in re.finditer(r"\{ id:'(\w+)', name:'([^']+)', area:'([^']+)', lat:([\d.]+), lon:([\d.]+), tide:'([^']+)', ws:'([^']+)', city:'(\d+)' \}", html):
    orig.append(dict(id=m[1], name=m[2], area=m[3], lat=float(m[4]), lon=float(m[5]), tide=m[6], ws=m[7], city=m[8], kind=0, src='最初から'))
lee = json.loads(re.search(r"const LEE_PT = (\{.*?\});", html).group(1))
for o in orig:
    if o['id'] in lee: o['lat'], o['lon'] = lee[o['id']]
ports = [dict(id=m[0], name=m[1], area=m[2], lat=float(m[3]), lon=float(m[4]), tide=m[5], ws=m[6], city=m[7], kind=int(m[8]), src='漁港')
         for m in re.findall(r"\['(p\d+)','([^']+)','([^']+)',([\d.]+),([\d.]+),'([^']+)','([^']+)','(\d+)',(\d)\]", html)]
print('最初から', len(orig), '漁港', len(ports))
naka = list(orig)
def similar(a, b):
    a2, b2 = re.sub(r'(浜|港|西|ノ|の|ケ|ヶ)', '', a), re.sub(r'(浜|港|西|ノ|の|ケ|ヶ)', '', b)
    if not a2 or not b2: return False
    if a2 == b2: return True
    return min(len(a2), len(b2)) >= 2 and (a2 in b2 or b2 in a2)
for p in ports:
    dup = [o for o in orig if km(o, p) < 1.0 and similar(o['name'], p['name'])]
    if dup: print('漁港を最初の場所にまとめる', p['name'], '→', dup[0]['name']); continue
    naka.append(p)
def nearest(pt, pool):
    return min(pool, key=lambda x: km(x, pt))
hama = json.load(open(os.path.join(D, 'hama.json')))['hama']
for h in hama:
    if h['ports']: continue                       # 漁港がある町・字は漁港の点を使う
    if h['coastPts'] < 10: print('海に面した長さが短いので外す', h['full']); continue
    nm = h['full']
    m = re.match(r'^(.+?)字(.+)$', nm)
    if m:
        a, b = m[1], m[2]
        nm = a if a in ('門脇', '湊', '渡波') else (b if any(similar(a, x['name']) for x in naka) else a)   # 町なかの字はまとめる
        nm = re.sub(r'の壱$', '', nm)
    nm = re.sub(r'^(雄勝町|北上町|河北町)', '', nm)
    cand = dict(id='h_' + nm, name=nm, lat=h['lat'], lon=h['lon'], kind=0, src='町・字')
    same = [x for x in naka if similar(x['name'], nm) and km(x, cand) < 12]
    if same: print('同じ名前の点があるので外す', h['full'], '→', same[0]['name']); continue
    close = [x for x in naka if km(x, cand) < 0.35]
    if close: print('近くに点があるので外す', h['full'], '→', close[0]['name']); continue
    nr = nearest(cand, ports + orig)
    cand.update(area=nr['area'], tide=nr['tide'], ws=nr['ws'], city=nr['city'])
    naka.append(cand)
# 十三浜の中の浜（OSM の目安を海ぎわへ寄せる）
def cellOf(lat, lon): return int((meta['n'] - lat) / (meta['n'] - meta['s']) * H), int((lon - meta['w']) / (meta['e'] - meta['w']) * W)
def latlon(j, i): return meta['n'] - (j + .5) / H * (meta['n'] - meta['s']), meta['w'] + (i + .5) / W * (meta['e'] - meta['w'])
def snap(lat, lon, rmax=40):
    j0, i0 = cellOf(lat, lon); best = None
    for j in range(j0 - rmax, j0 + rmax + 1):
        for i in range(i0 - rmax, i0 + rmax + 1):
            if not (0 < j < H - 1 and 0 < i < W - 1) or A[j, i] == 0: continue
            if (A[j - 1:j + 2, i - 1:i + 2] == 0).sum() < 3: continue   # 海に面した陸のマス
            d = (j - j0) ** 2 + (i - i0) ** 2
            if best is None or d < best[0]: best = (d, j, i)
    return latlon(best[1], best[2]), math.sqrt(best[0]) * 30
for nm, lat, lon in [('小滝', 38.6270782, 141.5277324), ('相川', 38.6031910, 141.5034968), ('小指', 38.6061189, 141.5040992),
                     ('大指', 38.5857519, 141.4867887), ('吉浜', 38.5766333, 141.4526296)]:
    (la, lo), d = snap(lat, lon)
    cand = dict(id='h_' + nm, name=nm, lat=round(la, 5), lon=round(lo, 5), kind=0, src='十三浜（OSMの目安）')
    if [x for x in naka if km(x, cand) < 0.35]: print('近くに点があるので外す', nm); continue
    nr = nearest(cand, ports); cand.update(area='北上', tide=nr['tide'], ws=nr['ws'], city=nr['city'])
    print('十三浜', nm, (la, lo), '寄せた距離', round(d), 'm'); naka.append(cand)
# 大別のなおし：長面浦・尾崎は河北、旧北上川の河口の町は石巻
for x in naka:
    if x['name'] in ('長面', '尾崎') or (x['lat'] > 38.54 and x['lon'] < 141.48 and x['area'] == '北上' and x['lat'] < 38.57): x['area'] = '河北'
for x in naka:
    if x['src'] == '町・字' and x['lon'] < 141.38 and x['lat'] > 38.40: x['area'] = '石巻'
from collections import Counter
print('中別', len(naka), Counter(x['area'] for x in naka))
for a in ('雄勝', '北上', '河北', '女川', '牡鹿', '石巻'):
    print(a, '：', '、'.join(x['name'] for x in sorted([y for y in naka if y['area'] == a], key=lambda y: -y['lat'])))
json.dump(naka, open('/tmp/naka.json', 'w'), ensure_ascii=False)
