# 港の形（防波堤・岸壁・桟橋・テトラ・船揚場など）を OpenStreetMap から取ってくる（Overpass）
# 出すもの：data/osm_port.json … 線と形（緯度経度は小数5けた）
#   k: 種類（breakwater 防波堤 / groyne 突堤 / pier 桟橋・岸壁 / quay 岸壁 / slipway 船揚場 / coast 海岸線 / harbour 港の範囲 / tetra 消波ブロック）
#   g: 点の並び [[lat,lon],...]、n: 名前（あれば）
# 地図のデータ © OpenStreetMap contributors（ODbL）
import json, os, sys, time, urllib.request, urllib.parse

HERE = os.path.dirname(__file__)
OUT = os.path.join(HERE, '..', 'data', 'osm_port.json')
S, W, N, E = 38.22, 141.12, 38.64, 141.64
Q = f"""[out:json][timeout:180];
(
  way["man_made"~"^(breakwater|groyne|pier|quay)$"]({S},{W},{N},{E});
  way["leisure"="slipway"]({S},{W},{N},{E});
  node["leisure"="slipway"]({S},{W},{N},{E});
  way["harbour"]({S},{W},{N},{E});
  way["landuse"="harbour"]({S},{W},{N},{E});
  way["seamark:type"~"harbour|mooring|breakwater"]({S},{W},{N},{E});
  way["natural"="coastline"]({S},{W},{N},{E});
  way["barrier"~"^(wave_breaker|breakwater)$"]({S},{W},{N},{E});
);
out tags geom;"""
URLS = ['https://overpass-api.de/api/interpreter', 'https://overpass.kumi.systems/api/interpreter', 'https://overpass.private.coffee/api/interpreter']
js = None
for u in URLS:
    for t in range(2):
        try:
            req = urllib.request.Request(u, data=urllib.parse.urlencode({'data': Q}).encode(), headers={'User-Agent': 'tsuri-tenki (github.com/spes-1007/tsuri-tenki)'})
            js = json.load(urllib.request.urlopen(req, timeout=240))
            print('取れた', u, len(js.get('elements', [])), flush=True)
            break
        except Exception as e:
            print('だめ', u, e, flush=True); time.sleep(10)
    if js:
        break
if not js:
    sys.exit(1)

def kind(tg):
    mm = tg.get('man_made', '')
    if mm in ('breakwater', 'groyne', 'pier', 'quay'):
        return mm
    if tg.get('barrier') in ('wave_breaker', 'breakwater'):
        return 'tetra'
    if tg.get('leisure') == 'slipway':
        return 'slipway'
    if tg.get('natural') == 'coastline':
        return 'coast'
    if 'harbour' in tg or tg.get('landuse') == 'harbour' or 'seamark:type' in tg:
        return 'harbour'
    return 'other'

feats, cnt = [], {}
for el in js['elements']:
    tg = el.get('tags', {})
    k = kind(tg)
    if el['type'] == 'node':
        g = [[round(el['lat'], 5), round(el['lon'], 5)]]
    else:
        g = [[round(p['lat'], 5), round(p['lon'], 5)] for p in el.get('geometry', []) if p]
    if not g:
        continue
    f = {'k': k, 'g': g}
    nm = tg.get('name') or tg.get('name:ja')
    if nm:
        f['n'] = nm
    feats.append(f)
    cnt[k] = cnt.get(k, 0) + 1
print('種類ごと', cnt, flush=True)
json.dump({'made': time.strftime('%Y-%m-%dT%H:%MZ', time.gmtime()), 'source': '© OpenStreetMap contributors (ODbL)', 'count': cnt, 'f': feats},
          open(OUT, 'w'), ensure_ascii=False, separators=(',', ':'))
print('大きさ', os.path.getsize(OUT))
