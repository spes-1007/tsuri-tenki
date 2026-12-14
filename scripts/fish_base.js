// index.html の FISH_T（魚の基本データ）を data/fish_base.json に書き出す。調整ツール（naibu.html）が読む
// 使い方: node scripts/fish_base.js（FISH_T を変えたら毎回）
const fs = require('fs');
const h = fs.readFileSync('index.html', 'utf8');
const i = h.indexOf('const FISH_T = ['), j = h.indexOf('\n];', i);
const FISH_T = eval(h.slice(i + 'const FISH_T = '.length, j + 2));
fs.writeFileSync('data/fish_base.json', JSON.stringify(FISH_T.map(f => ({ n: f.n, sp: f.sp || '', bt: !!f.bt, more: !!f.more, ok: f.ok || null, fair: f.fair || null, sal: f.sal || null, ng: f.ng || 0, g: f.g, gl: f.gl, b: f.b, src: f.src || [] }))));
console.log(FISH_T.length + '種');
