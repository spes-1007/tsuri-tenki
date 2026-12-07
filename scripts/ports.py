# 国土数値情報（漁港・平成18年度）から、石巻市・女川町の漁港の位置と名前を抜き出して data/ports.json に書く
# 一度だけ動かす係（漁港の位置はほとんど変わらないため）。読めなかったときは data/ports_debug.txt に中身の様子を書く
import io, json, os, re, sys, zipfile, urllib.request
import xml.etree.ElementTree as ET

URLS = [
    'https://nlftp.mlit.go.jp/ksj/gml/data/C09/C09-06/C09-06_GML.zip',
]
HERE = os.path.dirname(__file__)
OUT = os.path.join(HERE, '..', 'data', 'ports.json')
DBG = os.path.join(HERE, '..', 'data', 'ports_debug.txt')
# 石巻市・女川町のあたり（市町村コードが合わないときの保険）
BOX = (38.25, 38.70, 141.15, 141.65)  # 南, 北, 西, 東
CITY = {'04202': '石巻市', '04581': '女川町'}

dbg = []
def log(*a):
    s = ' '.join(str(x) for x in a); print(s); dbg.append(s)

def download():
    for u in URLS:
        try:
            req = urllib.request.Request(u, headers={'User-Agent': 'Mozilla/5.0 (tsuri-tenki; personal fishing weather page)'})
            with urllib.request.urlopen(req, timeout=120) as r:
                b = r.read()
            log('取れた', u, len(b), 'bytes')
            return b
        except Exception as e:
            log('取れなかった', u, repr(e))
    return None

def local(tag):
    return tag.rsplit('}', 1)[-1]

def parse_xml(raw):
    root = ET.fromstring(raw)
    pts = {}
    for el in root.iter():
        if local(el.tag) == 'Point':
            gid = next((v for k, v in el.attrib.items() if local(k) == 'id'), None)
            pos = next((c.text for c in el.iter() if local(c.tag) in ('pos', 'coordinates') and c.text), None)
            if gid and pos:
                nums = [float(x) for x in re.split(r'[\s,]+', pos.strip()) if x]
                if len(nums) >= 2:
                    pts[gid] = nums[:2]
    log('点の数', len(pts))
    feats = []
    for el in root.iter():
        kids = list(el)
        ref = None
        for c in kids:
            for k, v in c.attrib.items():
                if local(k) == 'href' and v.lstrip('#') in pts:
                    ref = v.lstrip('#')
            if ref is None:
                for p in c.iter():
                    if local(p.tag) == 'Point':
                        gid = next((v for k, v in p.attrib.items() if local(k) == 'id'), None)
                        if gid in pts:
                            ref = gid
        if ref is None:
            continue
        attrs = {local(c.tag): (c.text or '').strip() for c in kids if (c.text or '').strip()}
        feats.append({'tag': local(el.tag), 'pos': pts[ref], 'a': attrs})
    log('点を持つ地物の数', len(feats))
    if feats:
        log('例', json.dumps(feats[:3], ensure_ascii=False))
    return feats

def pick(a, *keys):
    for k in a:
        for want in keys:
            if want.lower() in k.lower():
                return a[k]
    return ''

def main():
    b = download()
    if not b:
        open(DBG, 'w').write('\n'.join(dbg)); sys.exit(0)
    z = zipfile.ZipFile(io.BytesIO(b))
    names = z.namelist()
    log('zipの中身', names[:40])
    xmls = [n for n in names if n.lower().endswith('.xml')]
    feats = []
    for n in xmls:
        raw = z.read(n)
        if b'Point' not in raw[:2000000]:
            continue
        log('読む', n, len(raw))
        try:
            feats += parse_xml(raw)
        except Exception as e:
            log('読めなかった', n, repr(e))
    if not feats and xmls:
        log('先頭の様子', z.read(xmls[0])[:4000].decode('utf-8', 'replace'))
    out = []
    for f in feats:
        p, a = f['pos'], f['a']
        lat, lon = (p[0], p[1]) if p[0] < 90 else (p[1], p[0])
        code = pick(a, 'administrativeArea', 'adminis', 'gyosei', 'code')
        name = pick(a, 'Name', 'name', 'meisho')
        inbox = BOX[0] <= lat <= BOX[1] and BOX[2] <= lon <= BOX[3]
        if not inbox and not any(code.startswith(c) for c in CITY):
            continue
        out.append({'name': name, 'lat': round(lat, 6), 'lon': round(lon, 6), 'code': code,
                    'kind': pick(a, 'class', 'type', 'shubetsu', 'category'), 'attrs': a})
    log('範囲内の漁港', len(out))
    for o in out:
        log(o['name'], o['lat'], o['lon'], o['code'], o['kind'])
    if out:
        json.dump({'source': '国土数値情報（漁港）平成18年度 国土交通省', 'ports': out}, open(OUT, 'w'), ensure_ascii=False, indent=1)
    open(DBG, 'w').write('\n'.join(dbg))

main()
