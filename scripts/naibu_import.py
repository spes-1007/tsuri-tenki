# 相棒が調整ツール（naibu.html）で保存した「釣り天気の中身.json」を確かめて data/naibu.json にする
# 使い方: python3 scripts/naibu_import.py 釣り天気の中身.json
import json, sys
d = json.load(open(sys.argv[1], encoding='utf-8'))
base = {f['n'] for f in json.load(open('data/fish_base.json', encoding='utf-8'))}
added = d.get('added', [])
for a in added:
    assert isinstance(a.get('n'), str) and 0 < len(a['n']) <= 20 and a['n'] not in base, ('足した魚の名前', a.get('n'))
    assert (a.get('ok') is None and a.get('pend')) or (len(a['ok']) == 2 and len(a['fair']) == 2), ('足した魚の水温', a['n'])
    assert a.get('sal') is None or len(a['sal']) == 2, ('足した魚の塩分', a['n'])
base |= {a['n'] for a in added}
bad = [n for n in d.get('myFish', []) + d.get('hidden', []) + list(d.get('fish', {})) if n not in base]
assert not bad, '知らない魚: ' + '、'.join(bad)
for n, o in d.get('fish', {}).items():
    for k, v in o.items():
        if k == 'name': assert isinstance(v, str) and 0 < len(v) <= 20, (n, v); continue
        assert k in ('ok', 'fair', 'sal') and len(v) == 2 and all(isinstance(x, (int, float)) for x in v), (n, k, v)
th = d['th']; assert th['ws0'] <= th['ws1'] and th['g0'] <= th['g1'] and th['wv0'] <= th['wv1'], th
assert all(isinstance(v, (int, float)) and v >= 0 for v in d['kari'].values()), d['kari']
out = {k: d[k] for k in ('v', 'saved', 'myFish', 'fish', 'th', 'judge', 'kari')}
out['hidden'] = d.get('hidden', [])
out['added'] = [{k: a.get(k) for k in ('n', 'sp', 'ok', 'fair', 'sal', 'bt', 'ng', 'g', 'gl', 'b', 'src', 'pend')} for a in added]
pend = [a['n'] for a in added if a.get('pend')]
if pend: print('★ ヒカリが調べる魚（水温・塩分・根拠と出典を調べて、added に入れてから上げる）:', '、'.join(pend))
out['myFish'] = [n for n in out['myFish'] if n not in out['hidden']]
json.dump(out, open('data/naibu.json', 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
print('登録', len(out['myFish']), '種／直した魚', len(out['fish']), '／保存', out['saved'])
