# 衛星（Sentinel-2、10m）の色から浅場の水深の手がかりを出す（Stumpf の色の比）
#   比 = ln(1000×青) ÷ ln(1000×緑)。浅いほど青が残りにくく緑が残る → 比が小さい…という関係を、何枚も重ねて真ん中の値をとる
#   海面のぎらつきは近赤外（B08）で引く（Hedley の方法）。雲・陸・波の白いところは SCL と近赤外ではずす
# 出すもの（data/）:
#   sdb_ratio.png … 比を 0〜255 にした白黒（0=データなし）。地図の網目は Webメルカトル（EPSG:3857）
#   sdb_ratio.json … 範囲（緯度経度）と比の目盛り、使った写真の一覧
# 水深(m) への直しは、あとで測った水深（ICESat-2 や自分の記録、海底の地図の線）で合わせる
import json, os, sys, math, datetime, urllib.request
import numpy as np
import rasterio
from rasterio.warp import reproject, Resampling, transform_bounds
from rasterio.windows import from_bounds
from PIL import Image

HERE = os.path.dirname(__file__)
OUTD = os.path.join(HERE, '..', 'data')
BBOX = [141.12, 38.22, 141.64, 38.64]
RES = 15.0                      # 出す網目（m、メルカトル上）。38.4°では実際は約12m
MAXSCENES = 20

def search():
    body = json.dumps({'collections': ['sentinel-2-l2a'], 'bbox': BBOX, 'datetime': '2023-01-01T00:00:00Z/2027-01-01T00:00:00Z',
                       'query': {'eo:cloud_cover': {'lt': 3}}, 'limit': 100}).encode()
    req = urllib.request.Request('https://earth-search.aws.element84.com/v1/search', data=body,
                                 headers={'Content-Type': 'application/json', 'User-Agent': 'tsuri-tenki'})
    fs = json.load(urllib.request.urlopen(req, timeout=120)).get('features', [])
    # 冬〜春（11〜4月）は海が澄みやすいので先に、雲の少ない順
    def key(f):
        m = int(f['properties']['datetime'][5:7])
        return (0 if m in (11, 12, 1, 2, 3, 4) else 1, f['properties'].get('eo:cloud_cover', 9))
    fs.sort(key=key)
    seen, out = set(), []
    for f in fs:
        d = f['properties']['datetime'][:10]
        if d in seen:
            continue
        seen.add(d)
        out.append(f)
        if len(out) >= MAXSCENES:
            break
    return out

# 出す網目（EPSG:3857）
def grid():
    from rasterio.transform import from_origin
    x0, y0, x1, y1 = transform_bounds('EPSG:4326', 'EPSG:3857', *BBOX)
    w, h = int((x1 - x0) / RES), int((y1 - y0) / RES)
    return from_origin(x0, y1, RES, RES), w, h, (x0, y0, x1, y1)

def read_band(href, tr, w, h, resamp=Resampling.bilinear):
    with rasterio.open(href) as src:
        b = transform_bounds('EPSG:3857', src.crs, *GB)
        win = from_bounds(*b, transform=src.transform).round_offsets().round_lengths()
        arr = src.read(1, window=win, boundless=True, fill_value=0).astype(np.float32)
        wtr = src.window_transform(win)
        dst = np.zeros((h, w), np.float32)
        reproject(arr, dst, src_transform=wtr, src_crs=src.crs, dst_transform=tr, dst_crs='EPSG:3857', resampling=resamp, src_nodata=0, dst_nodata=0)
        return dst

TR, W, H, GB = grid()
scenes = search()
print('写真', [s['properties']['datetime'][:10] for s in scenes], W, H, flush=True)
Bs, Gs, used = [], [], []
for f in scenes:
    a = f['assets']
    try:
        blue = read_band(a['blue']['href'], TR, W, H)
        green = read_band(a['green']['href'], TR, W, H)
        red = read_band(a['red']['href'], TR, W, H)
        nir = read_band(a['nir']['href'], TR, W, H)
        scl = read_band(a['scl']['href'], TR, W, H, Resampling.nearest)
    except Exception as e:
        print('読めない', f['id'], e, flush=True)
        continue
    # L2A は 10000 で割ると反射率（2022年以降は +1000 のずらしがある）
    # AWS のこのカタログは、ずらしをもう引いてある写真が多い（earthsearch:boa_offset_applied）。引いてなければ引く
    off = 0.0 if f['properties'].get('earthsearch:boa_offset_applied') else (1000.0 if f['properties']['datetime'][:10] >= '2022-01-25' else 0.0)
    B, G, R, N = [(x - off) / 10000.0 for x in (blue, green, red, nir)]
    water = (scl == 6) & (N < 0.05) & (B > 0) & (G > 0)
    if water.sum() < 1000:
        print('水が少ない', f['id'], flush=True)
        continue
    # ぎらつき取り：冬〜春の写真は太陽が低く、ぎらつきはほとんどないので、近赤外の一番少ない所（1%）を引くだけにする
    # （最初に入れた Hedley の傾きは、岸ぎわの明るい所に引っぱられて海の大半を消してしまった）
    nmin = float(np.percentile(N[water], 1))
    B = B - (N - nmin).clip(0, None) * 0.0
    stat = {k: [round(float(np.percentile(X[water], q)), 4) for q in (5, 50, 95)] for k, X in (('B', B), ('G', G), ('N', N))}
    print('明るさ', f['properties']['datetime'][:10], 'ずらし', off, int(water.sum()), int((scl == 6).sum()), stat, flush=True)
    ok = water & (B > 0.0005) & (G > 0.0005)
    Bm = np.where(ok, B, np.nan).astype(np.float32); Gm = np.where(ok, G, np.nan).astype(np.float32)
    Bs.append(Bm); Gs.append(Gm)
    used.append({'id': f['id'], 'date': f['properties']['datetime'][:10], 'cloud': f['properties'].get('eo:cloud_cover'), 'water_px': int(ok.sum()),
                 'g_median': round(float(np.nanmedian(Gm)), 4)})
    print('使った', used[-1], flush=True)

if not Bs:
    print('使える写真がありませんでした'); sys.exit(0)
Bc = np.nanpercentile(np.stack(Bs), 25, axis=0); Gc = np.nanpercentile(np.stack(Gs), 25, axis=0)
cnt = np.sum(~np.isnan(np.stack(Gs)), axis=0)
Bc[cnt < 3] = np.nan; Gc[cnt < 3] = np.nan
med = (np.log(1000 * Bc) / np.log(1000 * Gc)).astype(np.float32)
# 底が見える強さ：緑が、沖（岸から2km以上）のふつうの緑よりどれだけ明るいか
from scipy import ndimage
wat = ~np.isnan(Gc)
dist = ndimage.distance_transform_edt(wat) * RES * 0.78   # m（メルカトルの縮みを直す）
gdeep = float(np.nanmedian(Gc[wat & (dist > 2000)]))
exc = Gc - gdeep
ev = exc[wat]
elo, ehi = 0.0, float(np.percentile(ev[ev > 0], 98)) if (ev > 0).any() else 0.01
bimg = np.zeros(Gc.shape, np.uint8)
bimg[wat] = np.clip(1 + (exc[wat] - elo) / (ehi - elo) * 254, 1, 255).astype(np.uint8)
Image.fromarray(bimg).save(os.path.join(OUTD, 'sdb_bottom.png'), optimize=True)
# 見本の切り抜き（確かめ用）
import math
s0_, w0_, n0_, e0_ = [transform_bounds('EPSG:3857', 'EPSG:4326', *GB)[i] for i in (1, 0, 3, 2)]
fy = lambda la: math.log(math.tan(math.pi / 4 + math.radians(la) / 2))
yx = lambda la, lo: (int((fy(n0_) - fy(la)) / (fy(n0_) - fy(s0_)) * H), int((lo - w0_) / (e0_ - w0_) * W))
os.makedirs(os.path.join(OUTD, 'sdb_look'), exist_ok=True)
for nm, (la1, lo0, la0, lo1) in {'ogatsu': (38.545, 141.44, 38.49, 141.53), 'onagawa': (38.46, 141.43, 38.40, 141.53), 'ishinomaki': (38.43, 141.25, 38.37, 141.35), 'oshika': (38.33, 141.45, 38.27, 141.55)}.items():
    y0, x0 = yx(la1, lo0); y1, x1 = yx(la0, lo1)
    Image.fromarray(bimg[y0:y1, x0:x1]).save(os.path.join(OUTD, 'sdb_look', f'bottom_{nm}.png'), optimize=True)
print('沖の緑', gdeep, '上の端', ehi, flush=True)
v = med[~np.isnan(med)]
lo, hi = float(np.percentile(v, 1)), float(np.percentile(v, 99))
img = np.zeros((H, W), np.uint8)
m = ~np.isnan(med)
img[m] = np.clip(1 + (med[m] - lo) / (hi - lo) * 254, 1, 255).astype(np.uint8)
Image.fromarray(img).save(os.path.join(OUTD, 'sdb_ratio.png'), optimize=True)
w0, s0, e0, n0 = transform_bounds('EPSG:3857', 'EPSG:4326', *GB)
json.dump({'bounds': [s0, w0, n0, e0], 'width': W, 'height': H, 'res_m_mercator': RES, 'ratio_lo': lo, 'ratio_hi': hi, 'g_deep': gdeep, 'bottom_hi': ehi,
           'scenes': used, 'made': datetime.datetime.utcnow().isoformat(timespec='minutes') + 'Z',
           'note': '値 1〜255 = 比 lo〜hi の直線。0 = データなし。比が小さいほど浅い（目安）'},
          open(os.path.join(OUTD, 'sdb_ratio.json'), 'w'), ensure_ascii=False, indent=1)
print('できた', W, H, lo, hi, len(used), flush=True)
