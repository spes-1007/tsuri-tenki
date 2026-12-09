# 人工衛星 ICESat-2 のレーザーで測った海底（ATL24）を、石巻・女川・牡鹿・雄勝の範囲だけ取ってくる
#   NASA Earthdata のアカウントがいる（ギットハブの金庫 EARTHDATA_USERNAME / EARTHDATA_PASSWORD）
#   ATL24 の中身：class_ph 40=海底 41=海面、ortho_h=屈折を直した海底の高さ（EGM08）、surface_h=海面の高さ
#   深さ（その瞬間）= surface_h − ortho_h
# 出すもの（data/）:
#   atl24.json … 海底の点（緯度・経度・深さ・海底の高さ・確かさ・日付）
#   atl24_fit.json … 衛星の色（sdb_bottom.png・sdb_ratio.png）と深さの関係を調べた結果
import json, os, sys, math, glob, datetime, tempfile
import numpy as np

HERE = os.path.dirname(__file__)
OUTD = os.path.join(HERE, '..', 'data')
BBOX = (141.12, 38.22, 141.64, 38.64)   # 西・南・東・北
MAXG = 300

import earthaccess
import h5py

# 金庫の中身の前後に空白や改行が入っていると通らないので取る。中身は出さず、形だけ確かめて出す
for k in ('EARTHDATA_USERNAME', 'EARTHDATA_PASSWORD'):
    v = os.environ.get(k, '')
    print(k, '長さ', len(v), '前後の空白', v != v.strip(), '@を含む', '@' in v, '全角を含む', any(ord(ch) > 127 for ch in v), flush=True)
    os.environ[k] = v.strip()
auth = earthaccess.login(strategy='environment')
if not auth or not getattr(auth, 'authenticated', True):
    print('ログインできませんでした（金庫の名前か中身を確かめる）'); sys.exit(1)
print('ログインできた', flush=True)

res = []
for ver in ('002', '001', None):
    kw = dict(short_name='ATL24', bounding_box=BBOX, count=MAXG)
    if ver:
        kw['version'] = ver
    try:
        res = earthaccess.search_data(**kw)
    except Exception as e:
        print('探せない', ver, e, flush=True); res = []
    print('見つかった', ver, len(res), flush=True)
    if res:
        break
if not res:
    json.dump({'made': datetime.datetime.utcnow().isoformat(timespec='minutes') + 'Z', 'points': [], 'note': 'この範囲の ATL24 は見つからなかった'},
              open(os.path.join(OUTD, 'atl24.json'), 'w'), ensure_ascii=False)
    sys.exit(0)

tmp = tempfile.mkdtemp()
files = earthaccess.download(res, tmp)
print('落とした', len(files), sum(os.path.getsize(f) for f in files if os.path.exists(f)) // 1e6, 'MB', flush=True)

W0, S0, E0, N0 = BBOX
pts, gran = [], []
for f in sorted(files):
    name = os.path.basename(f)
    date = name.split('_')[1][:8] if '_' in name else ''
    n_all = n_bt = 0
    try:
        h = h5py.File(f, 'r')
    except Exception as e:
        print('開けない', name, e); continue
    for b in ('gt1l', 'gt1r', 'gt2l', 'gt2r', 'gt3l', 'gt3r'):
        if b not in h or 'class_ph' not in h[b]:
            continue
        g = h[b]
        lat = g['lat_ph'][:]; lon = g['lon_ph'][:]
        ins = (lat >= S0) & (lat <= N0) & (lon >= W0) & (lon <= E0)
        if not ins.any():
            continue
        cl = g['class_ph'][:]
        n_all += int(ins.sum())
        m = ins & (cl == 40)
        if not m.any():
            continue
        def rd(k, fill=np.nan):
            return g[k][:][m] if k in g else np.full(int(m.sum()), fill)
        oh = rd('ortho_h'); sh = rd('surface_h'); cf = rd('confidence'); sde = rd('sensor_depth_exceeded', 0); nf = rd('night_flag', -1)
        tvu = rd('sigma_tvu')
        for la, lo, o, s, c, x, nt, tv in zip(lat[m], lon[m], oh, sh, cf, sde, nf, tvu):
            if x == 1 or not np.isfinite(o) or not np.isfinite(s):
                continue
            pts.append([round(float(la), 5), round(float(lo), 5), round(float(s - o), 2), round(float(o), 2), round(float(c), 2), date, b, int(nt), round(float(tv), 2) if np.isfinite(tv) else None])
            n_bt += 1
    h.close()
    gran.append({'file': name, 'date': date, 'photons_in_box': n_all, 'seafloor': n_bt})
    print(name, '範囲内', n_all, '海底', n_bt, flush=True)

print('海底の点', len(pts), flush=True)
if pts:
    d = np.array([p[2] for p in pts]); c = np.array([p[4] for p in pts])
    print('深さ 5/50/95%', np.percentile(d, [5, 50, 95]).round(1), '確かさ0.6以上', int((c >= 0.6).sum()), flush=True)

json.dump({'made': datetime.datetime.utcnow().isoformat(timespec='minutes') + 'Z',
           'cols': ['lat', 'lon', 'depth_m（その瞬間の海面から）', 'ortho_h（EGM08）', 'confidence', 'date', 'beam', 'night', 'sigma_tvu'],
           'granules': gran, 'points': pts,
           'source': 'NASA NSIDC ATL24（ATLAS/ICESat-2 L3A Along Track Coastal and Nearshore Bathymetry）'},
          open(os.path.join(OUTD, 'atl24.json'), 'w'), ensure_ascii=False, separators=(',', ':'))

# ---- 衛星の色と深さの関係 ----
try:
    from PIL import Image
    J = json.load(open(os.path.join(OUTD, 'sdb_ratio.json')))
    bot = np.array(Image.open(os.path.join(OUTD, 'sdb_bottom.png'))).astype(np.float32)
    rat = np.array(Image.open(os.path.join(OUTD, 'sdb_ratio.png'))).astype(np.float32)
    H, Wd = bot.shape
    s, w, n, e = J['bounds']
    fy = lambda la: math.log(math.tan(math.pi / 4 + math.radians(la) / 2))
    rows = []
    for p in pts:
        if p[4] < 0.6:
            continue
        j = int((fy(n) - fy(p[0])) / (fy(n) - fy(s)) * H); i = int((p[1] - w) / (e - w) * Wd)
        if 0 <= j < H and 0 <= i < Wd and bot[j, i] > 0:
            r = J['ratio_lo'] + (rat[j, i] - 1) / 254 * (J['ratio_hi'] - J['ratio_lo']) if rat[j, i] > 0 else np.nan
            rows.append((p[2], -p[3], bot[j, i], r, p[0], p[1]))
    fit = {'n': len(rows)}
    if len(rows) >= 20:
        A = np.array(rows, dtype=float)
        dep = A[:, 1]   # EGM08 から下の深さ（潮でぶれない）
        for k, col in (('bottom', 2), ('ratio', 3)):
            ok = np.isfinite(A[:, col])
            if ok.sum() >= 20:
                x = A[ok, col]; y = dep[ok]
                a, b0 = np.polyfit(x, y, 1)
                rr = float(np.corrcoef(x, y)[0, 1])
                fit[k] = {'slope': float(a), 'icpt': float(b0), 'r': rr, 'n': int(ok.sum())}
        # 深さの帯ごとの、色の平均
        bins = [0, 2, 4, 6, 8, 10, 15, 20, 30, 50]
        tab = []
        for lo_, hi_ in zip(bins[:-1], bins[1:]):
            m = (dep >= lo_) & (dep < hi_)
            if m.sum():
                tab.append([lo_, hi_, int(m.sum()), round(float(np.mean(A[m, 2])), 1), round(float(np.nanmean(A[m, 3])), 4) if np.isfinite(A[m, 3]).any() else None])
        fit['by_depth'] = tab
    print('色と深さ', json.dumps(fit, ensure_ascii=False), flush=True)
    json.dump(fit, open(os.path.join(OUTD, 'atl24_fit.json'), 'w'), ensure_ascii=False, indent=1)
except Exception as ex:
    print('色と深さの比べに失敗', ex, flush=True)
