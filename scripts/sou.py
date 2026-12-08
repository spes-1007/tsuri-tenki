# 深さごとの水温（HYCOM ESPC-D-V02、約8kmの網目・3時間ごと・8日先まで）を、湾の外の数か所で1日1つずつ取って
# data/sou.json に貯める。表面と底の差から「層になっている／混ざっている／混ざり始め（ターンオーバー）」を見るため
# 画面（ブラウザ）からは HYCOM を直接読めない（CORS）ので、GitHub の係が取ってくる
import json, os, csv, io, datetime, urllib.request, urllib.parse

OUT = os.path.join(os.path.dirname(__file__), '..', 'data', 'sou.json')
URL = 'https://ncss.hycom.org/thredds/ncss/FMRC_ESPC-D-V02_t3z/FMRC_ESPC-D-V02_t3z_best.ncd'
# 湾の外（モデルで海になっている所）。名前は画面に出す
POINTS = {
    '追波湾': (38.58, 141.53),
    '雄勝湾の外': (38.50, 141.56),
    '女川湾の外': (38.44, 141.56),
    '牡鹿の東': (38.30, 141.58),
    '石巻湾': (38.33, 141.28),
}
KEEP_DAYS = 400
JST = datetime.timezone(datetime.timedelta(hours=9))


def fetch_point(lat, lon, t0, t1):
    q = urllib.parse.urlencode({'var': 'water_temp', 'latitude': lat, 'longitude': lon,
                                'time_start': t0, 'time_end': t1, 'timeStride': 8, 'accept': 'csv'})
    req = urllib.request.Request(URL + '?' + q, headers={'User-Agent': 'tsuri-tenki'})
    with urllib.request.urlopen(req, timeout=180) as r:
        txt = r.read().decode('utf-8', 'replace')
    rows = list(csv.reader(io.StringIO(txt)))
    head = [h.lower() for h in rows[0]]
    it = next(i for i, h in enumerate(head) if h.startswith('time'))
    iz = next(i for i, h in enumerate(head) if 'depth' in h or h.startswith('vertcoord'))
    iv = next(i for i, h in enumerate(head) if h.startswith('water_temp'))
    ila = next((i for i, h in enumerate(head) if h.startswith('lat')), None)
    ilo = next((i for i, h in enumerate(head) if h.startswith('lon')), None)
    prof, grid = {}, None
    for r in rows[1:]:
        if len(r) <= max(it, iz, iv):
            continue
        try:
            v, z = float(r[iv]), float(r[iz])
        except ValueError:
            continue
        if v != v or v < -5 or v > 40:   # 欠け（陸・海底より下）
            continue
        t = datetime.datetime.fromisoformat(r[it].replace('Z', '+00:00')).astimezone(JST)
        d = t.strftime('%Y-%m-%d')
        prof.setdefault(d, {})[str(int(z)) if z == int(z) else str(z)] = round(v, 2)
        if grid is None and ila is not None:
            grid = [float(r[ila]), float(r[ilo])]
    return prof, grid, txt[:300]


def main():
    try:
        with open(OUT, encoding='utf-8') as fp:
            data = json.load(fp)
    except Exception:
        data = {}
    now = datetime.datetime.now(datetime.timezone.utc)
    t0 = (now - datetime.timedelta(days=7)).strftime('%Y-%m-%dT03:00:00Z')   # 日本時間の正午ごろ
    t1 = (now + datetime.timedelta(days=8)).strftime('%Y-%m-%dT03:00:00Z')
    data['source'] = URL
    data['checked'] = now.astimezone(JST).isoformat(timespec='minutes')
    pts = data.get('points', {})
    errs = {}
    for name, (lat, lon) in POINTS.items():
        try:
            prof, grid, head = fetch_point(lat, lon, t0, t1)
        except Exception as e:
            errs[name] = str(e)[:300]
            continue
        p = pts.get(name, {'lat': lat, 'lon': lon, 'days': {}})
        p.update({'lat': lat, 'lon': lon, 'grid': grid})
        if not prof:
            errs[name] = 'データが空でした: ' + head
        p['days'].update(prof)   # 予報は新しいもので上書き
        cutoff = (now - datetime.timedelta(days=KEEP_DAYS)).strftime('%Y-%m-%d')
        p['days'] = {d: v for d, v in sorted(p['days'].items()) if d >= cutoff}
        pts[name] = p
    data['points'] = pts
    data['today'] = now.astimezone(JST).strftime('%Y-%m-%d')
    if errs:
        data['error'] = errs
    else:
        data.pop('error', None)
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    with open(OUT, 'w', encoding='utf-8') as fp:
        json.dump(data, fp, ensure_ascii=False, separators=(',', ':'))
    print(json.dumps({'checked': data['checked'], 'error': errs, 'n': {k: len(v['days']) for k, v in pts.items()}}, ensure_ascii=False))


if __name__ == '__main__':
    main()
