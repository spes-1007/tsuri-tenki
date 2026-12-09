# 漁港の「港の中の広さ」と「出入り口の幅」を、港の形（OpenStreetMap の海岸線・防波堤・岸壁）から目安で出す（手元で動かす）
#   1. 漁港のまわり 1.4km 四方を 5m の網目にして、海岸線・防波堤・岸壁・桟橋を「壁」として描く
#   2. 海（壁で囲まれていない、国土地理院の標高で 0 の所からつながる水）を塗る
#   3. 壁を少しずつ太らせて、港の中が外の海から切り離される太さを探す → 出入り口の幅 ≒ 太らせた幅
#   4. 切り離された水を、太らせる前の大きさに戻して面積を出す。出入り口の位置と、出入り口から一番遠い奥までの距離も出す
# 出すもの：data/port_flow.json { 漁港コード: {a: 面積m², w: 出入り口の幅m, e: [緯度,経度], far: 奥までm, n: 名前} }
# 深さは分からないので、画面で 第1・2種 3m、第3種より大きい港 5m と仮に置く
import json, math, os
import numpy as np
from PIL import Image, ImageDraw
from scipy import ndimage

D = os.path.join(os.path.dirname(__file__), '..', 'data')
ports = json.load(open(os.path.join(D, 'ports.json')))
ports = ports['ports'] if isinstance(ports, dict) else ports
osm = json.load(open(os.path.join(D, 'osm_port.json')))['f']
coast = json.load(open(os.path.join(D, 'osm_coast.json')))['f']
dj = json.load(open(os.path.join(D, 'dem30.json')))
dem = np.array(Image.open(os.path.join(D, 'dem30.png')))
if dem.ndim == 3:
    dem = dem[..., 0]

def dem_at(lat, lon):
    j = int((dj['n'] - lat) / (dj['n'] - dj['s']) * dj['height']); i = int((lon - dj['w']) / (dj['e'] - dj['w']) * dj['width'])
    if 0 <= j < dj['height'] and 0 <= i < dj['width']:
        return int(dem[j, i])
    return 255

CELL = 5.0
HALF = 700.0
walls_src = [f['g'] for f in osm if f['k'] in ('breakwater', 'groyne', 'pier', 'quay', 'tetra')] + coast
out = {}
for p in ports:
    la0, lo0 = p['lat'], p['lon']
    mlat, mlon = 111000.0, 111000.0 * math.cos(math.radians(la0))
    n = int(2 * HALF / CELL)
    to_px = lambda la, lo: ((lo - lo0) * mlon / CELL + n / 2, (la0 - la) * mlat / CELL + n / 2)
    img = Image.new('L', (n, n), 0); dr = ImageDraw.Draw(img)
    nl = 0
    for g in walls_src:
        if not any(abs(a - la0) * mlat < HALF + 200 and abs(b - lo0) * mlon < HALF + 200 for a, b in g):
            continue
        pts = [to_px(a, b) for a, b in g]
        if len(pts) >= 2:
            dr.line(pts, fill=1, width=2); nl += 1
    wall = np.array(img, bool)
    if nl == 0:
        continue
    # 海の種：国土地理院の標高が 0 で、壁から 40m 以上はなれた所
    seed = np.zeros((n, n), bool)
    dwall = ndimage.distance_transform_edt(~wall) * CELL
    for j in range(0, n, 6):
        for i in range(0, n, 6):
            la = la0 - (j - n / 2) * CELL / mlat; lo = lo0 + (i - n / 2) * CELL / mlon
            if dem_at(la, lo) == 0 and dwall[j, i] > 40:
                seed[j, i] = True
    lab, k = ndimage.label(~wall)
    ids = set(np.unique(lab[seed])) - {0}
    sea = np.isin(lab, list(ids))
    if sea.sum() < 100:
        continue
    # 漁港の点に一番近い海
    jj, ii = np.nonzero(sea)
    d0 = (jj - n / 2) ** 2 + (ii - n / 2) ** 2
    if d0.min() * CELL * CELL > 300 ** 2:
        continue
    found = None
    for r in range(2, 26):           # 太らせる半径（網目）。出入り口の幅 ≒ 2r × 5m（20〜250m）
        thick = ndimage.binary_dilation(wall, iterations=r)
        w2 = sea & ~thick
        l2, k2 = ndimage.label(w2)
        if k2 < 2:
            continue
        sizes = ndimage.sum(w2, l2, range(1, k2 + 1))
        big = int(np.argmax(sizes)) + 1
        # 漁港の点から 350m 以内にある、外の海（一番大きい塊）ではない塊
        cand = []
        for c in range(1, k2 + 1):
            if c == big or sizes[c - 1] * CELL * CELL < 2000:
                continue
            cj, ci = np.nonzero(l2 == c)
            dmin = math.sqrt(((cj - n / 2) ** 2 + (ci - n / 2) ** 2).min()) * CELL
            touches = cj.min() == 0 or ci.min() == 0 or cj.max() == n - 1 or ci.max() == n - 1
            if dmin < 350 and not touches:
                cand.append((sizes[c - 1], c))
        if cand:
            found = (r, l2, max(cand)[1], big)
            break
    if not found:
        continue
    r, l2, c, big = found
    # 太らせる前の大きさに戻す：海の各マスを、一番近い塊に入れる
    mark = np.where(l2 > 0, l2, 0)
    _, (ij, ii2) = ndimage.distance_transform_edt(mark == 0, return_indices=True)
    owner = mark[ij, ii2]
    basin = sea & (owner == c)
    outer = sea & (owner == big)
    area = float(basin.sum() * CELL * CELL)
    if area > 400000:
        continue
    # 出入り口：港の中と外の海が隣り合う所
    edge = basin & ndimage.binary_dilation(outer, iterations=1)
    if edge.sum() == 0:
        continue
    ej, ei = np.nonzero(edge)
    ecj, eci = ej.mean(), ei.mean()
    # 出入り口からの奥行き（港の中を歩いた距離）
    far = 0.0
    seedm = np.zeros_like(basin); seedm[ej, ei] = True
    dist = np.full(basin.shape, np.inf); dist[seedm] = 0
    frontier = seedm.copy(); step = 0
    while frontier.any() and step < 400:
        step += 1
        nb = ndimage.binary_dilation(frontier) & basin & np.isinf(dist)
        dist[nb] = step * CELL; frontier = nb
    if np.isfinite(dist[basin]).any():
        far = float(dist[basin & np.isfinite(dist)].max())
    width = max(edge.sum() * CELL * 0.8, 2 * r * CELL * 0.7)
    out[p['code']] = {'n': p['name'], 'a': round(area), 'w': round(min(width, 2 * r * CELL + 10)), 'e': [round(la0 - (ecj - n / 2) * CELL / mlat, 5), round(lo0 + (eci - n / 2) * CELL / mlon, 5)],
                      'far': round(far), 'kind': p.get('kind')}
    print(p['name'], out[p['code']])
json.dump({'note': '港の中の広さと出入り口の幅（OpenStreetMap の形から目安）', 'ports': out}, open(os.path.join(D, 'port_flow.json'), 'w'), ensure_ascii=False, separators=(',', ':'))
print('できた', len(out), '/', len(ports))
