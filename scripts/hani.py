"""浜ごとの「記録の写真に出す範囲」を作る → data/hani.json  {浜のid: [南, 西, 北, 東]}
材料：index.html の浜の位置、data/osm_port.json(防波堤・突堤などの線)、data/port_flow.json(港の出入り口)、data/dem30.png(陸と海)
決め方：浜の点から100m以内につながっている港の線を全部囲んで、まわりに余白。線がない浜は、海のほうへ少しずらした四角
海岸線から200mより離れている点(町の代表点など)は、いちばん近い海岸線へ寄せる
写真を見て手で直した分は NAOSHI に。{id: (東へ何m, 北へ何m, 横m, 縦m)}
"""
import json, math, os, re
from PIL import Image
R = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
rd = lambda p: json.load(open(os.path.join(R, p), encoding='utf-8'))
src = open(os.path.join(R, 'index.html'), encoding='utf-8').read()
S = [(a, n, float(x), float(y)) for a, n, x, y in re.findall(r"\{ id:'(\w+)', name:'([^']+)', area:'[^']+', lat:([\d.]+), lon:([\d.]+)", src)]
b = src[src.index('const PORTS = ['):src.index('const LEE_PT')]
S += [(a, n, float(x), float(y)) for a, n, x, y in re.findall(r"\['([^']+)','([^']+)','[^']+',\s*([\d.]+),\s*([\d.]+),", b)]
MY = 111320; MX = MY * math.cos(math.radians(38.45))
D = rd('data/dem30.json'); im = Image.open(os.path.join(R, 'data/dem30.png')).convert('L')
def land(la, lo):
    i = int((lo - D['w']) / (D['e'] - D['w']) * D['width']); j = int((D['n'] - la) / (D['n'] - D['s']) * D['height'])
    return not (0 <= i < D['width'] and 0 <= j < D['height']) or im.getpixel((i, j)) > 0
F = [f['g'] for f in rd('data/osm_port.json')['f'] if f['k'] != 'harbour']
def dense(g):   # 線を20mおきの点に
    o = [tuple(g[0])]
    for p, q in zip(g, g[1:]):
        n = max(1, int(math.hypot((q[0]-p[0])*MY, (q[1]-p[1])*MX) / 20))
        o += [(p[0]+(q[0]-p[0])*k/n, p[1]+(q[1]-p[1])*k/n) for k in range(1, n+1)]
    return o
F = [dense(g) for g in F]
d = lambda p, q: math.hypot((p[0]-q[0])*MY, (p[1]-q[1])*MX)
near = lambda p: min(S, key=lambda s: d(p, s[2:]))[0]
PAD, W0, H0, W1, H1, REACH = 30, 340, 190, 640, 420, 420   # 大きさは相棒が決めた明神(340×168m)に合わせた
C = [tuple(p) for f in rd('data/osm_coast.json')['f'] for p in f]
KIMARI = {'myojin': [38.51885, 141.48024, 38.52036, 141.48414]}   # 相棒が決めた範囲(12/28)。そのまま使う
NAOSHI = { 'h_相川': (0, 0, 440, 320), 'h_鷲神': (0, 60, 340, 220), 'p1420070': (0, 0, 340, 260), 'p1411040': (0, -30, 340, 220), 'h_大石原浜': (0, 80, 400, 300), 'p1410990': (0, -70, 380, 260), 'p1411080': (-40, 0, 400, 300), 'p1410860': (0, 0, 440, 300), 'p1410790': (0, 0, 400, 300), 'p1410680': (-40, 60, 400, 280), 'p1420060': (-110, 40, 400, 260),   # 12/28 航空写真で88か所を見て直した
 'kugunari': (0, 130, 340, 220), 'onagawa': (0, 0, 640, 420), 'p1410630': (0, 150, 340, 220), 'p1410635': (100, 0, 340, 220),
 'p1410690': (-180, 0, 340, 220), 'p1420077': (150, -130, 340, 220), 'p1410970': (60, 50, 340, 220), 'p1430050': (0, 0, 640, 420),
 'h_横浦': (0, 0, 450, 300), 'h_吉浜': (-100, 130, 340, 220), 'h_石浜': (100, -300, 340, 240), 'h_小積浜': (-230, -140, 340, 220), 'h_大指': (0, 0, 500, 340),
 'h_荻浜': (-60, -60, 340, 220), 'h_川口町': (-80, 0, 340, 220), 'h_三河町': (0, 0, 340, 220), 'h_南浜町': (0, -90, 340, 220), 'h_南光町': (0, -110, 340, 220),
}
PLACE = {'ishinomaki': (38.4185, 141.2765)}   # 点そのものが沖にあるもの
STAY = {'h_吉浜', 'h_川口町', 'h_三河町', 'h_南浜町'}     # 点のままで水ぎわが写っている
out, kinds = {}, {}
for sid, name, la, lo in S:
    la, lo = PLACE.get(sid, (la, lo)); p0 = (la, lo); pts = [p0]
    rest = [g for g in F if min(d(q, p0) for q in g) < REACH and near(min(g, key=lambda q: d(q, p0))) == sid]
    moved = True
    while moved:
        moved = False
        for g in rest[:]:
            if any(d(q, p) < (160 if len(pts) == 1 else 100) for q in g for p in pts): pts += [q for q in g if d(q, p0) < 700]; rest.remove(g); moved = True
    has = len(pts) > 1
    if not has:   # 海のほうへずらす
        q = min(C, key=lambda c: d(c, p0))
        if d(q, p0) > 200 and sid not in STAY and sid not in PLACE: la, lo = q
        vx = vy = 0
        for a in range(0, 360, 15):
            for r in range(60, 301, 60):
                y, x = r*math.cos(math.radians(a)), r*math.sin(math.radians(a))
                if not land(la + y/MY, lo + x/MX): vy += math.cos(math.radians(a)); vx += math.sin(math.radians(a))
        n = math.hypot(vx, vy) or 1; pts = [(la + 50*vy/n/MY, lo + 50*vx/n/MX)]
    s, nn, w, e = min(p[0] for p in pts), max(p[0] for p in pts), min(p[1] for p in pts), max(p[1] for p in pts)
    cy, cx = (s+nn)/2, (w+e)/2
    h = min(H1, max(H0, (nn-s)*MY + 2*PAD)); ww = min(W1, max(W0, (e-w)*MX + 2*PAD))
    # 上限で切るときは、浜の点が必ず入るように中心を寄せる
    cy = min(max(cy, la - (h/2-PAD)/MY), la + (h/2-PAD)/MY) if has else cy; cx = min(max(cx, lo - (ww/2-PAD)/MX), lo + (ww/2-PAD)/MX) if has else cx
    if sid in PLACE: ww, h = W1, H1
    if sid in NAOSHI: dx, dy, ww, h = NAOSHI[sid]; cy += dy/MY; cx += dx/MX
    out[sid] = [round(cy - h/2/MY, 5), round(cx - ww/2/MX, 5), round(cy + h/2/MY, 5), round(cx + ww/2/MX, 5)]
    kinds[sid] = (name, '線あり' if has else '線なし', round(ww), round(h))
out.update(KIMARI)
json.dump(out, open(os.path.join(R, 'data/hani.json'), 'w'), separators=(',', ':'))
print(len(out)); [print(k, *v) for k, v in kinds.items()]
