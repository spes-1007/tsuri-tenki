# 深さごとの水温（HYCOM ESPC-D-V02、約8kmの網目・3時間ごと・8日先まで）を、湾の外の数か所で1日1つずつ取って
# data/sou.json に貯める。表面と底の差から「層になっている／混ざっている／混ざり始め（ターンオーバー）」を見るため
# 画面（ブラウザ）からは HYCOM を直接読めない（CORS）ので、GitHub の係が取ってくる
import json, os, datetime, urllib.request

OUT = os.path.join(os.path.dirname(__file__), '..', 'data', 'sou.json')
# 湾の外（モデルで海になっている所）。名前は画面に出す
POINTS = {
    '追波湾': (38.60, 141.56),
    '雄勝湾の外': (38.50, 141.56),
    '女川湾の外': (38.44, 141.56),
    '牡鹿の東': (38.30, 141.58),
    '石巻湾': (38.33, 141.28),
}
KEEP_DAYS = 400
JST = datetime.timezone(datetime.timedelta(hours=9))


DAP = 'https://tds.hycom.org/thredds/dodsC/FMRC_ESPC-D-V02_t3z/FMRC_ESPC-D-V02_t3z_best.ncd'
_axes = {}


def get(url, timeout=240):
    req = urllib.request.Request(url, headers={'User-Agent': 'tsuri-tenki'})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.read().decode('utf-8', 'replace')


def ascii_values(txt):
    # OPeNDAP の ascii：区切り線のあとに「名前[n]」の行、その下に数字。格子は「[i][j][k], 値, 値…」
    body = txt.split('---------------------------------------------', 1)[-1]
    out = []
    for line in body.splitlines()[1:]:
        line = line.strip()
        if not line:
            continue
        if line.startswith('['):
            line = line.split(',', 1)[1] if ',' in line else ''
        for x in line.split(','):
            x = x.strip()
            try:
                out.append(float(x))
            except ValueError:
                pass
    return out


def axes():
    if _axes:
        return _axes
    das = get(DAP + '.das', 120)
    import re
    m = re.search(r'time \{[^}]*?units "([^"]+)"', das, re.S)
    unit = m.group(1) if m else 'hours since 2000-01-01 00:00:00'
    base = datetime.datetime.fromisoformat(re.search(r'since (\d{4}-\d\d-\d\d[ T]\d\d:\d\d:\d\d)', unit).group(1).replace(' ', 'T')).replace(tzinfo=datetime.timezone.utc)
    step = 3600 if unit.startswith('hours') else 86400 if unit.startswith('days') else 60
    _axes['time'] = [base + datetime.timedelta(seconds=v * step) for v in ascii_values(get(DAP + '.ascii?time'))]
    _axes['lat'] = ascii_values(get(DAP + '.ascii?lat'))
    _axes['lon'] = ascii_values(get(DAP + '.ascii?lon'))
    _axes['depth'] = ascii_values(get(DAP + '.ascii?depth'))
    return _axes


def fetch_point(lat, lon, t0, t1):
    A = axes()
    near = lambda arr, v: min(range(len(arr)), key=lambda i: abs(arr[i] - v))
    j = near(A['lat'], lat)
    lon360 = lon % 360
    i = near(A['lon'], lon360 if max(A['lon']) > 180 else lon)
    ts = [k for k, t in enumerate(A['time']) if t0 <= t <= t1 and t.hour == 3]   # 日本時間の正午
    if not ts:
        return {}, None, 'その期間の時刻がありません'
    k0, k1 = ts[0], ts[-1]
    stride = 1 if len(ts) < 2 else ts[1] - ts[0]
    nz = len(A['depth'])
    txt = get(f"{DAP}.ascii?water_temp[{k0}:{stride}:{k1}][0:1:{nz - 1}][{j}][{i}]")
    vals = ascii_values(txt)
    want = list(range(k0, k1 + 1, stride))
    prof = {}
    for a, k in enumerate(want):
        d = A['time'][k].astimezone(JST).strftime('%Y-%m-%d')
        for b in range(nz):
            idx = a * nz + b
            if idx >= len(vals):
                break
            v = vals[idx]
            if v != v or v < -5 or v > 40:
                continue
            z = A['depth'][b]
            prof.setdefault(d, {})[str(int(z)) if z == int(z) else str(z)] = round(v, 2)
    return prof, [A['lat'][j], A['lon'][i]], txt[:200]


def main():
    try:
        with open(OUT, encoding='utf-8') as fp:
            data = json.load(fp)
    except Exception:
        data = {}
    now = datetime.datetime.now(datetime.timezone.utc)
    t0 = now - datetime.timedelta(days=7)
    t1 = now + datetime.timedelta(days=9)
    data['source'] = DAP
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
    # 画面用の軽い版：直近21日と先の予報だけ、深さは50mまで
    since = (now - datetime.timedelta(days=21)).astimezone(JST).strftime('%Y-%m-%d')
    light = {k: data[k] for k in ('checked', 'today') if k in data}
    light['points'] = {n: {'lat': p['lat'], 'lon': p['lon'], 'days': {d: {z: v for z, v in pr.items() if float(z) <= 50}
                                                                        for d, pr in p['days'].items() if d >= since}}
                       for n, p in pts.items() if p.get('days')}
    with open(OUT.replace('sou.json', 'sou_now.json'), 'w', encoding='utf-8') as fp:
        json.dump(light, fp, ensure_ascii=False, separators=(',', ':'))
    print(json.dumps({'checked': data['checked'], 'error': errs, 'n': {k: len(v['days']) for k, v in pts.items()}}, ensure_ascii=False))


if __name__ == '__main__':
    main()
