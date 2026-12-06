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

NUM = r'(-?\d{1,2}\.\d|[-－―‐]|欠測|欠)'

def parse(text):
    # 気仙沼から亘理までの並びがいちばん短く収まる場所を、表の部分とみなす
    best = None
    for m in re.finditer('気仙沼', text):
        seg = text[m.start(): m.start() + 1500]
        if all(s in seg for s in STATIONS):
            end = seg.index('亘理') + 60
            if best is None or end < len(best):
                best = seg[:end]
    if not best:
        return None, None
    before = text[: text.index(best)]
    dates = re.findall(r'(20\d\d)\s*[/年.]\s*(\d{1,2})\s*[/月.]\s*(\d{1,2})', before[-600:])
    date = None
    if dates:
        y, mo, d = map(int, dates[-1])
        date = f'{y:04d}-{mo:02d}-{d:02d}'
    vals = {}
    for i, s in enumerate(STATIONS):
        start = best.index(s)
        stop = best.index(STATIONS[i + 1]) if i + 1 < len(STATIONS) else len(best)
        nums = re.findall(NUM, best[start + len(s): stop])
        f = [float(x) if re.match(r'-?\d', x) else None for x in nums[:2]]
        while len(f) < 2:
            f.append(None)
        if all(v is None or -2 <= v <= 35 for v in f):
            vals[s] = {'10': f[0], '15': f[1]}
    return date, vals

def main():
    try:
        with open(OUT, encoding='utf-8') as fp:
            data = json.load(fp)
    except Exception:
        data = {'source': URL, 'stations': STATIONS, 'history': []}
    now = datetime.datetime.now(JST)
    data['checked'] = now.isoformat(timespec='minutes')
    try:
        raw_html = fetch(URL)
        text = to_text(raw_html)
        date, vals = parse(text)
    except Exception as e:
        data['error'] = f'取得できませんでした: {e}'
        date, vals, text, raw_html = None, None, '', ''
    ok = vals and sum(1 for v in vals.values() if v['10'] is not None or v['15'] is not None) >= 3
    if ok:
        date = date or now.strftime('%Y-%m-%d')
        data.pop('error', None)
        data.pop('debug', None)
        data['latest'] = {'date': date, 'values': vals}
        hist = [h for h in data.get('history', []) if h.get('date') != date]
        for s, v in vals.items():
            hist.append({'date': date, 'st': s, 't10': v['10'], 't15': v['15']})
        cutoff = (now - datetime.timedelta(days=KEEP_DAYS)).strftime('%Y-%m-%d')
        data['history'] = sorted([h for h in hist if h['date'] >= cutoff], key=lambda h: (h['date'], STATIONS.index(h['st']) if h['st'] in STATIONS else 99))
    else:
        data.setdefault('error', '表を読み取れませんでした')
        i = text.find('定地水温')
        data['debug'] = text[max(0, i - 200): i + 1500] if text else ''
        try:
            j = raw_html.find('江島')
            data['debug_html'] = raw_html[max(0, j - 3000): j + 3000]
            data['debug_links'] = sorted(set(re.findall(r'(?:src|href)=["\']([^"\']+)', raw_html)))[:200]
        except Exception:
            pass
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    with open(OUT, 'w', encoding='utf-8') as fp:
        json.dump(data, fp, ensure_ascii=False, indent=1)
    print(json.dumps({k: data.get(k) for k in ('checked', 'latest', 'error')}, ensure_ascii=False))

if __name__ == '__main__':
    main()
