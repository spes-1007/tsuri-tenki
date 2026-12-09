# 港の形（防波堤・岸壁・桟橋・テトラ・船揚場など）を OpenStreetMap から取ってくる（Geofabrik の切り出し＋osmium）
# 出すもの：data/osm_port.json … 線と形（緯度経度は小数5けた）
#   k: 種類（breakwater 防波堤 / groyne 突堤 / pier 桟橋・岸壁 / quay 岸壁 / slipway 船揚場 / coast 海岸線 / harbour 港の範囲 / tetra 消波ブロック）
#   g: 点の並び [[lat,lon],...]、n: 名前（あれば）
# 地図のデータ © OpenStreetMap contributors（ODbL）
import json, os, sys, time

HERE = os.path.dirname(__file__)
OUT = os.path.join(HERE, '..', 'data', 'osm_port.json')
S, W, N, E = 38.22, 141.12, 38.64, 141.64
# Overpass は混んでいて返事が来ないことが多いので、Geofabrik の東北の切り出し（毎日更新）を落として osmium で範囲と種類をしぼる
import subprocess
PBF = '/tmp/tohoku.osm.pbf'
if not os.path.exists(PBF):
    subprocess.run(['curl', '-sSL', '-o', PBF, 'https://download.geofabrik.de/asia/japan/tohoku-latest.osm.pbf'], check=True)
subprocess.run(['osmium', 'extract', '-b', f'{W},{S},{E},{N}', '-s', 'complete_ways', PBF, '-o', '/tmp/box.osm.pbf', '--overwrite'], check=True)
subprocess.run(['osmium', 'tags-filter', '/tmp/box.osm.pbf', 'w/man_made=breakwater,groyne,pier,quay', 'nw/leisure=slipway', 'w/harbour', 'w/landuse=harbour',
                'w/seamark:type', 'w/natural=coastline', 'w/barrier=wave_breaker,breakwater', '-o', '/tmp/port.osm.pbf', '--overwrite'], check=True)
subprocess.run(['osmium', 'export', '/tmp/port.osm.pbf', '-f', 'geojsonseq', '-x', 'print_record_separator=false', '-a', 'type', '-o', '/tmp/port.geojsonl', '--overwrite',
                '--geometry-types=point,linestring,polygon'], check=True)
els = []
for line in open('/tmp/port.geojsonl'):
    ft = json.loads(line)
    gm = ft['geometry']; tg = dict(ft.get('properties') or {})
    if gm['type'] == 'Point':
        cs = [gm['coordinates']]
    elif gm['type'] == 'LineString':
        cs = gm['coordinates']
    elif gm['type'] == 'Polygon':
        cs = gm['coordinates'][0]
    elif gm['type'] == 'MultiPolygon':
        cs = gm['coordinates'][0][0]
    else:
        continue
    els.append({'tags': tg, 'pts': cs})
print('取れた', len(els), flush=True)

def kind(tg):
    mm = tg.get('man_made', '')
    if mm in ('breakwater', 'groyne', 'pier', 'quay'):
        return mm
    if tg.get('barrier') in ('wave_breaker', 'breakwater'):
        return 'tetra'
    if tg.get('leisure') == 'slipway' or 'slipway' in json.dumps(tg):
        return 'slipway'
    if tg.get('natural') == 'coastline':
        return 'coast'
    if 'harbour' in tg or tg.get('landuse') == 'harbour' or 'seamark:type' in tg:
        return 'harbour'
    return 'other'

feats, cnt = [], {}
for el in els:
    tg = el['tags']
    k = kind(tg)
    g = [[round(c[1], 5), round(c[0], 5)] for c in el['pts']]
    if not g:
        continue
    f = {'k': k, 'g': g}
    nm = tg.get('name') or tg.get('name:ja')
    if nm:
        f['n'] = nm
    feats.append(f)
    cnt[k] = cnt.get(k, 0) + 1
print('種類ごと', cnt, flush=True)
# 地図に出す分（海岸線は地図にもう描いてあるので外す）と、港の中の流れの計算に使う海岸線を分ける
made = time.strftime('%Y-%m-%dT%H:%MZ', time.gmtime())
json.dump({'made': made, 'source': '© OpenStreetMap contributors (ODbL)', 'count': cnt, 'f': [f for f in feats if f['k'] != 'coast']},
          open(OUT, 'w'), ensure_ascii=False, separators=(',', ':'))
json.dump({'made': made, 'source': '© OpenStreetMap contributors (ODbL)', 'f': [f['g'] for f in feats if f['k'] == 'coast']},
          open(OUT.replace('osm_port', 'osm_coast'), 'w'), ensure_ascii=False, separators=(',', ':'))
print('大きさ', os.path.getsize(OUT))
