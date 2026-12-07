# 浜（中別）の一覧を作る係。
# 国の統計（e-Stat 国勢調査2020 小地域＝町・字の境）から、石巻市・女川町で海に面した町・字を拾い、
# 海ぎわの代表の点を決めて data/hama.json に書く。漁港がその浜の中にあれば漁港の位置を使う。
# 海かどうかは data/dem30.png（標高0で、地図の端の海とつながっているマス）で見る
import io, json, math, os, re, sys, urllib.request, zipfile
from collections import deque, Counter
import numpy as np
from PIL import Image
import shapefile
from shapely.geometry import shape, Point
from shapely.ops import unary_union

HERE = os.path.dirname(__file__); D = os.path.join(HERE, '..', 'data')
CODES = {'04202': '石巻市', '04581': '女川町'}
URL = 'https://www.e-stat.go.jp/gis/statmap-search/data?dlserveyId=A002005212020&code={c}&coordSys=1&format=shape&downloadType=5&datum=2011'
log = []
def say(*a):
    s = ' '.join(str(x) for x in a); print(s); log.append(s)

# --- 標高と海 ---
meta = json.load(open(os.path.join(D, 'dem30.json')))
A = np.array(Image.open(os.path.join(D, 'dem30.png')).convert('L'))
H, W = A.shape
sea = np.zeros_like(A, dtype=bool)
q = deque()
for j in range(H):
    for i in (W - 1,):
        if A[j, i] == 0: sea[j, i] = True; q.append((j, i))
for i in range(W):
    if A[H - 1, i] == 0 and not sea[H - 1, i]: sea[H - 1, i] = True; q.append((H - 1, i))
while q:
    j, i = q.popleft()
    for dj, di in ((1, 0), (-1, 0), (0, 1), (0, -1)):
        y, x = j + dj, i + di
        if 0 <= y < H and 0 <= x < W and not sea[y, x] and A[y, x] == 0: sea[y, x] = True; q.append((y, x))
say('海のマス', int(sea.sum()), '/', H * W)
def cell(lat, lon):
    i = int((lon - meta['w']) / (meta['e'] - meta['w']) * W); j = int((meta['n'] - lat) / (meta['n'] - meta['s']) * H)
    return j, i
def near_sea(lat, lon, r=2):
    j, i = cell(lat, lon)
    if not (0 <= j < H and 0 <= i < W): return False
    return bool(sea[max(0, j - r):j + r + 1, max(0, i - r):i + r + 1].any())
def sea_ratio(lat, lon, r=20):  # 半径600mのうち海の割合（川や入り江の奥を見分ける目安）
    j, i = cell(lat, lon)
    if not (0 <= j < H and 0 <= i < W): return 0
    b = sea[max(0, j - r):j + r + 1, max(0, i - r):i + r + 1]
    return round(float(b.mean()), 3)

# --- 漁港（今のページの一覧） ---
html = open(os.path.join(HERE, '..', 'index.html'), encoding='utf-8').read()
ports = [dict(id=m[0], name=m[1], area=m[2], lat=float(m[3]), lon=float(m[4]), tide=m[5], ws=m[6], city=m[7], kind=int(m[8]))
         for m in re.findall(r"\['(p\d+)','([^']+)','([^']+)',([\d.]+),([\d.]+),'([^']+)','([^']+)','(\d+)',(\d)\]", html)]
say('漁港', len(ports))

# --- 町・字 ---
groups = {}
for code, city in CODES.items():
    url = URL.format(c=code)
    req = urllib.request.Request(url, headers={'User-Agent': 'Mozilla/5.0 tsuri-tenki'})
    b = urllib.request.urlopen(req, timeout=120).read()
    say(city, 'zip', len(b))
    z = zipfile.ZipFile(io.BytesIO(b)); names = z.namelist(); say(names)
    base = [n[:-4] for n in names if n.lower().endswith('.shp')][0]
    r = shapefile.Reader(shp=io.BytesIO(z.read(base + '.shp')), dbf=io.BytesIO(z.read(base + '.dbf')), encoding='cp932')
    flds = [f[0] for f in r.fields[1:]]; say('項目', flds)
    for sr in r.shapeRecords():
        rec = dict(zip(flds, sr.record))
        nm = (rec.get('S_NAME') or '').strip()
        if not nm: continue
        g = shape(sr.shape.__geo_interface__)
        b2 = re.sub(r'[０-９0-9一二三四五六七八九十]+丁目$', '', nm)
        groups.setdefault((city, b2), []).append(g)
say('町・字（丁目をまとめた数）', len(groups))

def area_of(city, nm, lat, lon):
    if city == '女川町': return '女川'
    for p, a in (('雄勝町', '雄勝'), ('北上町', '北上'), ('河北町', '河北')):
        if nm.startswith(p): return a
    pp = min(ports, key=lambda p: (p['lat'] - lat) ** 2 + ((p['lon'] - lon) * .78) ** 2)
    return pp['area'] if pp['area'] not in ('雄勝', '北上', '女川') else '石巻'

out = []
for (city, nm), gs in sorted(groups.items()):
    g = unary_union(gs)
    if g.is_empty: continue
    ring = g.boundary
    L = ring.length; n = max(8, int(L / 0.0003))
    pts = [ring.interpolate(k / n, normalized=True) for k in range(n)]
    coast = [(p.y, p.x) for p in pts if near_sea(p.y, p.x)]
    if not coast: continue
    c = g.representative_point()
    inside = [p for p in ports if g.buffer(0.0015).contains(Point(p['lon'], p['lat']))]
    if inside:
        best = max(inside, key=lambda p: (p['kind'], -((p['lat'] - c.y) ** 2 + (p['lon'] - c.x) ** 2)))
        lat, lon, how = best['lat'], best['lon'], '漁港'
    else:
        lat, lon = min(coast, key=lambda t: (t[0] - c.y) ** 2 + ((t[1] - c.x) * .78) ** 2); how = '海ぎわ'
    short = re.sub(r'^(雄勝町|北上町|河北町)', '', nm)
    np_ = min(ports, key=lambda p: (p['lat'] - lat) ** 2 + ((p['lon'] - lon) * .78) ** 2)
    out.append(dict(name=short, full=nm, city=city, area=area_of(city, nm, lat, lon), lat=round(lat, 5), lon=round(lon, 5), how=how,
                    ports=[p['id'] for p in inside], coastPts=len(coast), seaRatio=sea_ratio(lat, lon),
                    tide=np_['tide'], ws=np_['ws'], code=np_['city']))
say('海に面した町・字', len(out))
for o in out: say(o['area'], o['name'], o['how'], o['ports'], o['coastPts'], o['seaRatio'])
used = {i for o in out for i in o['ports']}
say('どの浜にも入らなかった漁港', [p['name'] for p in ports if p['id'] not in used])
json.dump({'source': '政府統計の総合窓口(e-Stat) 国勢調査2020 小地域境界（石巻市・女川町）、国土地理院 標高タイル、国土数値情報 漁港', 'hama': out}, open(os.path.join(D, 'hama.json'), 'w'), ensure_ascii=False, indent=0)
open(os.path.join(D, 'hama_debug.txt'), 'w').write('\n'.join(log))
