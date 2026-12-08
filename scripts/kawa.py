# 標高（data/dem30.png）から、海に流れ込む沢・川の「出口」と集水域の広さ（km²）を出して data/kawa.json に書く。
# 手元で一度動かせばよい（Pillow と numpy を使う）。浜ごとの塩分の見込みに使う
# やり方：海のマスから陸へ、低い順に水を逆にたどる（priority-flood）。
#   どのマスも「自分を水没させた隣のマス」へ流れるとみなし、最後にたどり着いた海ぎわのマスを出口とする
#   出口ごとにマスの数×900m²を足し、近い出口（300m以内）はまとめる
# 北上川・旧北上川は範囲の外から来る水が大半なので、河口の近く（1.5km以内）の出口は外す（そちらは洪水予報の流れる量を使う）
import json, os, heapq
import numpy as np
from PIL import Image

HERE = os.path.dirname(__file__)
M = json.load(open(os.path.join(HERE, '..', 'data', 'dem30.json')))
A = np.array(Image.open(os.path.join(HERE, '..', 'data', 'dem30.png')).convert('L'), dtype=np.int32)
H, W = A.shape
BIG = [(38.572, 141.462), (38.4135, 141.3075)]   # 北上川・旧北上川の河口
lat_of = lambda j: M['n'] - (j + 0.5) / H * (M['n'] - M['s'])
lon_of = lambda i: M['w'] + (i + 0.5) / W * (M['e'] - M['w'])

# 海：標高0のマスのうち、細い所（川の水面・低い田んぼ）を削ってから残る大きな水面。幅300m未満の川は陸として扱う
from scipy import ndimage
zero = A == 0
core = ndimage.binary_erosion(zero, iterations=5)
lab, n = ndimage.label(core)
size = ndimage.sum(core, lab, range(1, n + 1))
edge = set(np.unique(np.concatenate([lab[0], lab[-1], lab[:, 0], lab[:, -1]]))) - {0}
keep = [k + 1 for k in range(n) if (k + 1) in edge or size[k] * 900 / 1e6 >= 2]
sea = ndimage.binary_dilation(np.isin(lab, keep), iterations=5) & zero
outlet = np.full((H, W), -1, dtype=np.int64)
done = np.zeros((H, W), dtype=bool)
pq = []
N8 = [(-1, -1), (-1, 0), (-1, 1), (0, -1), (0, 1), (1, -1), (1, 0), (1, 1)]
# 海ぎわの陸マスを出口として始める
for j in range(H):
    for i in range(W):
        if sea[j, i]:
            done[j, i] = True
for j in range(H):
    for i in range(W):
        if sea[j, i]:
            continue
        for dj, di in N8:
            y, x = j + dj, i + di
            if 0 <= y < H and 0 <= x < W and sea[y, x]:
                outlet[j, i] = j * W + i
                heapq.heappush(pq, (int(A[j, i]), j, i))
                done[j, i] = True
                break
while pq:
    h, j, i = heapq.heappop(pq)
    for dj, di in N8:
        y, x = j + dj, i + di
        if 0 <= y < H and 0 <= x < W and not done[y, x]:
            done[y, x] = True
            outlet[y, x] = outlet[j, i]
            heapq.heappush(pq, (max(int(A[y, x]), h), y, x))

ids, cnt = np.unique(outlet[outlet >= 0], return_counts=True)
pts = []
for o, c in zip(ids, cnt):
    km2 = c * 900 / 1e6
    if km2 < 0.3:
        continue
    j, i = divmod(int(o), W)
    pts.append([lat_of(j), lon_of(i), km2])
# 近い出口をまとめる（大きい順に、300m以内を吸収）
pts.sort(key=lambda p: -p[2])
merged = []
for la, lo, k in pts:
    for m in merged:
        if ((m[0] - la) * 111) ** 2 + ((m[1] - lo) * 87) ** 2 < 0.3 ** 2:
            m[2] += k
            break
    else:
        merged.append([la, lo, k])
out = []
for la, lo, k in merged:
    if any(((la - a) * 111) ** 2 + ((lo - b) * 87) ** 2 < 1.5 ** 2 for a, b in BIG):
        continue
    out.append([round(la, 5), round(lo, 5), round(k, 2)])
out.sort(key=lambda p: -p[2])
json.dump({'source': '国土地理院の標高（dem30.png）から計算した沢・川の出口と集水域（km²）。北上川・旧北上川の河口付近は除く',
           'outlets': out}, open(os.path.join(HERE, '..', 'data', 'kawa.json'), 'w'), ensure_ascii=False, separators=(',', ':'))
print(len(out), 'か所。大きい順:', out[:15])
