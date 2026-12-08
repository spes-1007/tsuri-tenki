# 宮城水産NAVIの「定地水温情報」（県内7か所・10時と15時）を読み取り、data/suion.json に貯める
# GitHub Actions から数時間おきに動かす。読み取りに失敗しても、前のデータは消さない
import json, re, html, os, sys, datetime, urllib.request, urllib.error, urllib.parse

URL = 'https://suisan-navi.pref.miyagi.jp/'
OUT = os.path.join(os.path.dirname(__file__), '..', 'data', 'suion.json')
STATIONS = ['気仙沼', '歌津', '江島', '田代島', '佐須浜', '桂島', '亘理']
JST = datetime.timezone(datetime.timedelta(hours=9))
KEEP_DAYS = 400

def intermediate_context(host):
    # 県のサーバーが中間証明書を送ってこないときは、証明書に書かれた発行元(AIA)から中間証明書を取り寄せて
    # 検証つきで読み直す（検証を切ることはしない）
    import ssl, subprocess, tempfile
    pem = ssl.get_server_certificate((host, 443))
    info = subprocess.run(['openssl', 'x509', '-noout', '-text'], input=pem, capture_output=True, text=True).stdout
    m = re.search(r'CA Issuers - URI:(\S+)', info)
    if not m:
        raise RuntimeError('中間証明書の場所が分かりませんでした')
    der = urllib.request.urlopen(m.group(1), timeout=60).read()
    inter = ssl.DER_cert_to_PEM_cert(der) if not der.startswith(b'-----') else der.decode()
    ctx = ssl.create_default_context()
    with tempfile.NamedTemporaryFile('w', suffix='.pem', delete=False) as fp:
        fp.write(inter)
    ctx.load_verify_locations(fp.name)
    return ctx

def fetch(url):
    import ssl
    req = urllib.request.Request(url, headers={'User-Agent': 'Mozilla/5.0 (tsuri-tenki; personal fishing weather page)'})
    try:
        r = urllib.request.urlopen(req, timeout=60)
    except urllib.error.URLError as e:
        if not isinstance(getattr(e, 'reason', None), ssl.SSLCertVerificationError):
            raise
        host = urllib.parse.urlparse(url).hostname
        r = urllib.request.urlopen(req, timeout=60, context=intermediate_context(host))
    with r:
        raw = r.read()
        cs = r.headers.get_content_charset()
    m = re.search(rb'charset=["\']?([\w-]+)', raw[:3000])
    for enc in [cs, m.group(1).decode() if m else None, 'utf-8', 'cp932']:
        if not enc:
            continue
        try:
            return raw.decode(enc)
        except Exception:
            pass
    return raw.decode('utf-8', 'replace')

def to_text(h):
    h = re.sub(r'(?is)<(script|style)[^>]*>.*?</\1>', ' ', h)
    h = re.sub(r'(?s)<[^>]+>', ' ', h)
    h = html.unescape(h).replace('　', ' ')
    return re.sub(r'\s+', ' ', h)

NUM = r'(?:-?\d{1,2}\.\d|[―\-－‐]|欠測|欠)'

def parse_rows(text):
    # 表は「年月日 気仙沼（杉ノ下） 歌津 … 亘理 10時 15時 ×7」の見出しのあとに
    # 「2026/12/6 ― ― 13.5 13.7 …」と、地点の順に10時・15時の値が14個並ぶ
    head = re.search(r'年月日\s*気仙沼.*?亘理\s*((?:10時\s*15時\s*){7})', text)
    if not head:
        return {}
    order = re.findall(r'気仙沼|歌津|江島|田代島|佐須浜|桂島|亘理', text[head.start(): head.start(1)])
    if order != STATIONS:
        return {}
    rows = {}
    for m in re.finditer(r'(20\d\d)/(\d{1,2})/(\d{1,2})((?:\s+' + NUM + r'){14})(?![\d.])', text[head.end():]):
        date = f'{int(m.group(1)):04d}-{int(m.group(2)):02d}-{int(m.group(3)):02d}'
        nums = re.findall(NUM, m.group(4))
        f = [float(x) if re.match(r'-?\d', x) else None for x in nums]
        if len(f) != 14 or any(v is not None and not (-2 <= v <= 35) for v in f):
            continue
        rows[date] = {s: {'10': f[2 * k], '15': f[2 * k + 1]} for k, s in enumerate(STATIONS)}
    return rows

# ===== 見込み水温の記録（あとで当たり具合を出すため）=====
# 画面（index.html の sstEst）と同じ計算：見込み = 観測点の予報モデルの水温（1日の平均） − ずれ
# ずれ = 「予報モデル − 実測」の、実測のある直近5日（10日以内）の真ん中の値。実測は10時と15時の平均で、前後3日の真ん中から1.5℃以上離れた値ははじく
ST_LL = {'江島': (38.395, 141.597), '田代島': (38.297, 141.424)}
FC_KEEP_DAYS = 90

def median(a):
    b = sorted(x for x in a if x is not None)
    n = len(b)
    return None if not n else (b[(n - 1) // 2] if n % 2 else (b[n // 2 - 1] + b[n // 2]) / 2)

def add_day(d, k):
    return (datetime.date.fromisoformat(d) + datetime.timedelta(days=k)).isoformat()

def obs_clean(history, st):
    raw = {}
    for x in history:
        if x['st'] != st:
            continue
        v = [t for t in (x.get('t10'), x.get('t15')) if t is not None]
        if v:
            raw[x['date']] = sum(v) / len(v)
    out = {}
    for d, v in raw.items():
        nb = [raw[add_day(d, k)] for k in (-3, -2, -1, 1, 2, 3) if add_day(d, k) in raw]
        if len(nb) >= 2 and abs(v - median(nb)) > 1.5:
            continue
        out[d] = v
    return out

def model_sst():
    ns = list(ST_LL)
    q = urllib.parse.urlencode({
        'latitude': ','.join(str(ST_LL[n][0]) for n in ns), 'longitude': ','.join(str(ST_LL[n][1]) for n in ns),
        'timezone': 'Asia/Tokyo', 'past_days': 10, 'forecast_days': 7, 'daily': 'sea_surface_temperature_mean'})
    req = urllib.request.Request('https://marine-api.open-meteo.com/v1/marine?' + q, headers={'User-Agent': 'tsuri-tenki'})
    with urllib.request.urlopen(req, timeout=60) as r:
        j = json.load(r)
    arr = j if isinstance(j, list) else [j]
    out = {}
    for n, a in zip(ns, arr):
        d = a.get('daily') or {}
        out[n] = {t: v for t, v in zip(d.get('time', []), d.get('sea_surface_temperature_mean', [])) if v is not None}
    return out

def record_forecast(data, today):
    try:
        m = model_sst()
    except Exception as e:
        data['fc_error'] = f'予報の水温を取れませんでした: {e}'
        return
    data.pop('fc_error', None)
    fc = data.get('fc', {})
    snap = {}
    for st, md in m.items():
        o = obs_clean(data.get('history', []), st)
        ds = sorted(d for d in o if add_day(today, -10) < d <= today and d in md)[-5:]
        if len(ds) < 2:
            continue
        bias = median([md[d] - o[d] for d in ds])
        snap[st] = {'bias': round(bias, 2), 'n': len(ds),
                    'est': {d: round(v - bias, 2) for d, v in md.items() if d > today}}
    if snap:
        fc[today] = snap   # 同じ日に何度か動いたら、その日の最後の見込みで上書き
    cutoff = add_day(today, -FC_KEEP_DAYS)
    data['fc'] = {d: v for d, v in sorted(fc.items()) if d >= cutoff}

def main():
    try:
        with open(OUT, encoding='utf-8') as fp:
            data = json.load(fp)
    except Exception:
        data = {}
    data['source'] = URL
    data['stations'] = STATIONS
    for k in ('debug', 'debug_html', 'debug_links', 'error'):
        data.pop(k, None)
    now = datetime.datetime.now(JST)
    data['checked'] = now.isoformat(timespec='minutes')
    rows, texts = {}, []
    # トップページ（今日）と「過去10日間」のページの両方を読む
    for url in (URL, URL + 'suion_top'):
        try:
            t = to_text(fetch(url))
            texts.append(t)
            rows.update({d: v for d, v in parse_rows(t).items() if d not in rows or url == URL})
        except Exception as e:
            data['error'] = f'{url} を取得できませんでした: {e}'
    have = {d: v for d, v in rows.items() if sum(1 for x in v.values() if x['10'] is not None or x['15'] is not None) >= 1}
    if have:
        hist = {(h['date'], h['st']): h for h in data.get('history', [])}
        for d, v in have.items():
            for st, x in v.items():
                old = hist.get((d, st), {})
                # 欠測で上書きして、前に取れていた値を消さない
                hist[(d, st)] = {'date': d, 'st': st,
                                 't10': x['10'] if x['10'] is not None else old.get('t10'),
                                 't15': x['15'] if x['15'] is not None else old.get('t15')}
        cutoff = (now - datetime.timedelta(days=KEEP_DAYS)).strftime('%Y-%m-%d')
        data['history'] = sorted([h for h in hist.values() if h['date'] >= cutoff],
                                 key=lambda h: (h['date'], STATIONS.index(h['st'])))
        last = max(have)
        data['latest'] = {'date': last, 'values': have[last]}
    else:
        data.setdefault('error', '表を読み取れませんでした')
        t = texts[0] if texts else ''
        i = t.find('定地水温')
        data['debug'] = t[max(0, i - 200): i + 1500]
    record_forecast(data, now.strftime('%Y-%m-%d'))
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    with open(OUT, 'w', encoding='utf-8') as fp:
        json.dump(data, fp, ensure_ascii=False, indent=1)
    print(json.dumps({k: data.get(k) for k in ('checked', 'latest', 'error')}, ensure_ascii=False))

if __name__ == '__main__':
    main()
