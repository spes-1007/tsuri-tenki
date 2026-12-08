# data/sdb_bottom.png（底が見える強さ）から、地図に重ねる「浅場の帯」の絵 data/sdb_shallow.png を作る（手元で動かす）
#   ・川の水面など細い水（幅300m未満）は外す
#   ・岸から800mより沖は外す（リアスの湾は岸からすぐ深くなるので、底が見えるのは岸ぎわだけ）
#   ・石巻湾（東経141.40より西・北緯38.44より南）は川の濁りが強く、色が水深を表さないので外す
#   ・明るさ 70 → 薄い、200以上 → 濃い。色は黄色
import json, math, os
import numpy as np
from PIL import Image
from scipy import ndimage
D = os.path.join(os.path.dirname(__file__), '..', 'data')
J = json.load(open(os.path.join(D, 'sdb_ratio.json')))
b = np.array(Image.open(os.path.join(D, 'sdb_bottom.png'))).astype(np.float32)
H, W = b.shape
s, w, n, e = J['bounds']
wat = b > 0
core = ndimage.binary_erosion(wat, iterations=10)          # 15m × 10 = 150m。幅300m未満を落とす
lab, k = ndimage.label(core)
size = ndimage.sum(core, lab, range(1, k + 1))
keep = np.isin(lab, [i + 1 for i in range(k) if size[i] * 225 / 1e6 >= 2])
sea = ndimage.binary_dilation(keep, iterations=10) & wat
dist = ndimage.distance_transform_edt(sea) * J['res_m_mercator'] * 0.78
fy = lambda la: math.log(math.tan(math.pi / 4 + math.radians(la) / 2))
lat = np.array([math.degrees(2 * math.atan(math.exp(fy(n) - (j + 0.5) / H * (fy(n) - fy(s)))) - math.pi / 2) for j in range(H)])
lon = w + (np.arange(W) + 0.5) / W * (e - w)
turbid = (lat[:, None] < 38.44) & (lon[None, :] < 141.40)
a = np.clip((b - 70) / 130, 0, 1)
a[~sea | (dist > 800) | turbid] = 0
out = np.zeros((H, W, 4), np.uint8)
out[..., 0] = 255; out[..., 1] = 214; out[..., 2] = 64
out[..., 3] = (a * 200).astype(np.uint8)
Image.fromarray(out, 'RGBA').save(os.path.join(D, 'sdb_shallow.png'), optimize=True)
print('できた', os.path.getsize(os.path.join(D, 'sdb_shallow.png')), int((a > 0).sum()))
