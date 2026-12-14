# 相棒のPCの「釣る魚の登録.md」（行の頭が ○ の魚＝登録）から data/myfish.json を作る
# 使い方: python scripts/myfish.py 釣る魚の登録.md
import json, re, sys
src = open(sys.argv[1], encoding='utf-8').read()
html = open('index.html', encoding='utf-8').read()
blk = html[html.index('const FISH_T = ['):]
known = re.findall(r"\n  \{ n:'([^']+)'", blk[:blk.index('\n];')])
on, bad = [], []
for line in src.splitlines():
    m = re.match(r"\s*([○〇◯oO×xX✕])\s*([^（(\s]+)", line)
    if not m: continue
    n = m.group(2)
    if n not in known: bad.append(n); continue
    if m.group(1) in '○〇◯oO': on.append(n)
if bad: print('知らない名前:', '、'.join(bad))
json.dump(on, open('data/myfish.json', 'w', encoding='utf-8'), ensure_ascii=False)
print(len(on), '種を登録:', '、'.join(on))
