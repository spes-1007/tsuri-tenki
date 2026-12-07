# 国土地理院の標高タイル（dem_png・ズーム14）から、石巻市・女川町の沿岸の標高を30mの網目にまとめて
# data/dem30.png（白黒。1目盛り=2m、海と欠測は0）と data/dem30.json（範囲）に書く係。
# 風裏の判定（風上に高い陸地があるか）にページの中で使う。一度だけ動かせばよい
import json, math, os, struct, sys, time, urllib.request, urllib.error, zlib

HERE = os.path.dirname(__file__)
OUT_PNG = os.path.join(HERE, '..', 'data', 'dem30.png')
OUT_JSON = os.path.join(HERE, '..', 'data', 'dem30.json')
S, N, W, E = 38.22, 38.64, 141.12, 141.64   # 範囲（南・北・西・東）
STEP_M = 30.0
Z = 14
URL = 'https://cyberjapandata.gsi.go.jp/xyz/dem_png/{z}/{x}/{y}.png'

def png_decode(b):
    # 8bit RGB / RGBA の PNG だけ読む（標準ライブラリだけで）
    assert b[:8] == b'\x89PNG\r\n\x1a\n'
    i, idat, w = 8, b'', None
    while i < len(b):
        ln = struct.unpack('>I', b[i:i+4])[0]; typ = b[i+4:i+8]; data = b[i+8:i+8+ln]; i += 12 + ln
        if typ == b'IHDR':
            w, h, depth, ctype = struct.unpack('>IIBB', data[:10])
            assert depth == 8 and ctype in (2, 6), (depth, ctype)
            bpp = 3 if ctype == 2 else 4
        elif typ == b'IDAT':
            idat += data
    raw = zlib.decompress(idat)
    stride = w * bpp
    rows, prev, p = [], bytearray(stride), 0
    for _ in range(h):
        f = raw[p]; line = bytearray(raw[p+1:p+1+stride]); p += 1 + stride
        for x in range(stride):
            a = line[x-bpp] if x >= bpp else 0
            up = prev[x]; c = prev[x-bpp] if x >= bpp else 0
            if f == 1: line[x] = (line[x] + a) & 255
            elif f == 2: line[x] = (line[x] + up) & 255
            elif f == 3: line[x] = (line[x] + ((a + up) >> 1)) & 255
            elif f == 4:
                pa, pb, pc = abs(up - c), abs(a - c), abs(a + up - 2*c)
                pr = a if pa <= pb and pa <= pc else (up if pb <= pc else c)
                line[x] = (line[x] + pr) & 255
        rows.append(line); prev = line
    return w, h, bpp, rows

def tile_heights(x, y):
    req = urllib.request.Request(URL.format(z=Z, x=x, y=y), headers={'User-Agent': 'Mozilla/5.0 (tsuri-tenki; personal fishing weather page)'})
    try:
        with urllib.request.urlopen(req, timeout=60) as r:
            b = r.read()
    except urllib.error.HTTPError as e:
        if e.code == 404:
            return None   # 全部が海のタイルは無い
        raise
    w, h, bpp, rows = png_decode(b)
    out = []
    for row in rows:
        line = []
        for k in range(w):
            R, G, B = row[k*bpp], row[k*bpp+1], row[k*bpp+2]
            v = (R << 16) | (G << 8) | B
            if v == 1 << 23: hm = 0.0
            elif v < 1 << 23: hm = v * 0.01
            else: hm = (v - (1 << 24)) * 0.01
            line.append(max(0.0, hm))
        out.append(line)
    return out

def lonlat_to_px(lon, lat):
    n = 2 ** Z
    x = (lon + 180) / 360 * n
    y = (1 - math.log(math.tan(math.radians(lat)) + 1 / math.cos(math.radians(lat))) / math.pi) / 2 * n
    return x * 256, y * 256

def main():
    lat0 = (S + N) / 2
    dlat = STEP_M / 111320.0
    dlon = STEP_M / (111320.0 * math.cos(math.radians(lat0)))
    W_PX = int(round((E - W) / dlon)); H_PX = int(round((N - S) / dlat))
    print('網目', W_PX, 'x', H_PX)
    x0, y0 = lonlat_to_px(W, N); x1, y1 = lonlat_to_px(E, S)
    tx0, tx1, ty0, ty1 = int(x0 // 256), int(x1 // 256), int(y0 // 256), int(y1 // 256)
    print('タイル', tx1 - tx0 + 1, 'x', ty1 - ty0 + 1)
    tiles = {}
    for ty in range(ty0, ty1 + 1):
        for tx in range(tx0, tx1 + 1):
            for k in range(3):
                try:
                    tiles[(tx, ty)] = tile_heights(tx, ty); break
                except Exception as e:
                    print('再試行', tx, ty, repr(e)); time.sleep(3)
            else:
                print('取れなかった', tx, ty); sys.exit(1)
            time.sleep(0.05)
    print('取れたタイル', sum(1 for v in tiles.values() if v), '/ 海だけ', sum(1 for v in tiles.values() if v is None))
    # 網目の1マス（30m）の中で一番高い値を使う（尾根を落とさないため）
    img = bytearray(W_PX * H_PX)
    for j in range(H_PX):
        latA = N - j * dlat; latB = latA - dlat
        _, pyA = lonlat_to_px(W, latA); _, pyB = lonlat_to_px(W, latB)
        for i in range(W_PX):
            lonA = W + i * dlon; lonB = lonA + dlon
            pxA, _ = lonlat_to_px(lonA, latA); pxB, _ = lonlat_to_px(lonB, latA)
            best = 0.0
            for py in range(int(pyA), max(int(pyA) + 1, int(pyB))):
                for px in range(int(pxA), max(int(pxA) + 1, int(pxB))):
                    t = tiles.get((px // 256, py // 256))
                    if t:
                        v = t[py % 256][px % 256]
                        if v > best: best = v
            img[j * W_PX + i] = min(255, int(round(best / 2)))
    # 白黒PNGで書く
    raw = b''.join(b'\x00' + bytes(img[j*W_PX:(j+1)*W_PX]) for j in range(H_PX))
    def chunk(t, d): return struct.pack('>I', len(d)) + t + d + struct.pack('>I', zlib.crc32(t + d) & 0xffffffff)
    png = b'\x89PNG\r\n\x1a\n' + chunk(b'IHDR', struct.pack('>IIBBBBB', W_PX, H_PX, 8, 0, 0, 0, 0)) + chunk(b'IDAT', zlib.compress(raw, 9)) + chunk(b'IEND', b'')
    open(OUT_PNG, 'wb').write(png)
    json.dump({'s': S, 'n': N, 'w': W, 'e': E, 'width': W_PX, 'height': H_PX, 'mPerUnit': 2, 'stepM': STEP_M,
               'source': '国土地理院 標高タイル（基盤地図情報数値標高モデル dem_png ズーム14）を30mの網目にまとめ、各マスの最高値を2m単位で記録'},
              open(OUT_JSON, 'w'), ensure_ascii=False)
    print('書いた', len(png), 'bytes')

main()
