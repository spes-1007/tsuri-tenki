# 衛星で浅場の水深を出す前の下調べ：
#  1) Sentinel-2（10mの写真）の雲の少ない日の一覧（AWS の公開カタログ。ログイン不要）
#  2) ICESat-2 ATL24（レーザーで測った海の水深の点）が SlideRule から取れるか
# 結果を data/sdb_probe.json に書く。うまくいったら本番の scripts/sdb.py を作る
import json, os, sys, traceback, urllib.request

OUT = os.path.join(os.path.dirname(__file__), '..', 'data', 'sdb_probe.json')
BBOX = [141.12, 38.22, 141.64, 38.64]   # 西・南・東・北
res = {}

# 1) Sentinel-2
try:
    body = json.dumps({'collections': ['sentinel-2-l2a'], 'bbox': BBOX, 'datetime': '2023-01-01T00:00:00Z/2026-12-31T00:00:00Z',
                       'query': {'eo:cloud_cover': {'lt': 5}}, 'limit': 100}).encode()
    req = urllib.request.Request('https://earth-search.aws.element84.com/v1/search', data=body,
                                 headers={'Content-Type': 'application/json', 'User-Agent': 'tsuri-tenki'})
    j = json.load(urllib.request.urlopen(req, timeout=120))
    feats = j.get('features', [])
    res['s2'] = [{'id': f['id'], 'date': f['properties'].get('datetime'), 'cloud': f['properties'].get('eo:cloud_cover'),
                  'tile': f['properties'].get('s2:mgrs_tile') or f['properties'].get('grid:code'),
                  'bands': sorted(f.get('assets', {}).keys())[:30],
                  'blue': f.get('assets', {}).get('blue', {}).get('href')} for f in feats]
    res['s2_n'] = len(feats)
except Exception:
    res['s2_error'] = traceback.format_exc()[-1500:]

# 2) ICESat-2 ATL24
try:
    import sliderule
    res['sliderule_version'] = getattr(sliderule, '__version__', '?')
    res['sliderule_dir'] = [x for x in dir(sliderule) if not x.startswith('_')]
    sliderule.init('slideruleearth.io', verbose=False)
    poly = [{'lon': BBOX[0], 'lat': BBOX[1]}, {'lon': BBOX[2], 'lat': BBOX[1]}, {'lon': BBOX[2], 'lat': BBOX[3]},
            {'lon': BBOX[0], 'lat': BBOX[3]}, {'lon': BBOX[0], 'lat': BBOX[1]}]
    tried = {}
    gdf = None
    for name, call in [
        ('run atl24x', lambda: sliderule.run('atl24x', {'poly': poly})),
        ('run atl24x confidence', lambda: sliderule.run('atl24x', {'poly': poly, 'atl24': {'class_ph': ['bathymetry']}})),
    ]:
        try:
            gdf = call()
            tried[name] = f'ok {len(gdf)} 行'
            break
        except Exception as e:
            tried[name] = traceback.format_exc()[-800:]
    res['atl24_tried'] = tried
    if gdf is not None and len(gdf):
        res['atl24_cols'] = list(map(str, gdf.columns))
        res['atl24_head'] = json.loads(gdf.head(20).drop(columns=['geometry'], errors='ignore').to_json(orient='records', default_handler=str))
        try:
            g = gdf.copy()
            g['lon'] = g.geometry.x
            g['lat'] = g.geometry.y
            res['atl24_n'] = int(len(g))
            res['atl24_bbox'] = [float(g.lon.min()), float(g.lat.min()), float(g.lon.max()), float(g.lat.max())]
        except Exception:
            res['atl24_geo_error'] = traceback.format_exc()[-500:]
except Exception:
    res['sliderule_error'] = traceback.format_exc()[-1500:]

os.makedirs(os.path.dirname(OUT), exist_ok=True)
json.dump(res, open(OUT, 'w'), ensure_ascii=False, indent=1, default=str)
print(json.dumps({k: (v if k in ('s2_n', 'atl24_n', 'atl24_tried', 'sliderule_version') else '…') for k, v in res.items()}, ensure_ascii=False)[:3000])
