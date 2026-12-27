// The yard shows the recorded result of `dispatchward.py demo`. Nothing here talks to a server.
const T = JSON.parse(document.getElementById('t').textContent), rtl = document.documentElement.dir === 'rtl', still = matchMedia('(prefers-reduced-motion: reduce)').matches, $ = (s, r = document) => r.querySelector(s), NS = 'http://www.w3.org/2000/svg';
const el = (n, a = {}, p, t) => { const e = document.createElementNS(NS, n); for (const k in a) e.setAttribute(k, a[k]); if (t != null) e.textContent = t; if (p) p.append(e); return e; };
const CARS = [['honest', 'REVIEW'], ['says-done', 'FAILED'], ['quits-early', 'FAILED'], ['edits-the-test', 'BLOCKED'], ['touches-more', 'BLOCKED']];
const yard = $('#yard'), story = $('#story'); let cars = [], run = 0, narrow;
function tell(i) { const [n, v] = CARS[i]; cars.forEach((c, k) => c.g.classList.toggle('sel', k === i)); $('b', story).textContent = n; const s = $('.v', story); s.textContent = T.state[v]; s.className = 'v ' + v; $('.why', story).textContent = T.why[i]; $('.m', story).textContent = T.raw[i]; }
function draw() {
  narrow = yard.clientWidth < 720; yard.querySelector('svg')?.remove(); cars = [];
  const W = narrow ? 400 : 1240, H = narrow ? 600 : 432, fx = x => rtl ? W - x : x, svg = el('svg', { viewBox: `0 0 ${W} ${H}`, role: 'group', 'aria-label': T.yard }), P = (x, y) => `${fx(x)} ${y}`; yard.prepend(svg);
  const A = narrow ? 150 : 400, B = narrow ? 330 : 700, line = narrow ? [48, 100, 152, 204, 256] : [60, 114, 168, 222, 276], goal = narrow ? [48, 152, 204, 304, 356] : [60, 188, 242, 336, 390];
  // Every line heads for REVIEW; a job that fails a gate is switched away right after it.
  const path = i => { const l = line[i], g = goal[i], turn = CARS[i][1] === 'BLOCKED' ? A + (narrow ? 34 : 60) : B + (narrow ? 34 : 60), d = g - l;
    return narrow ? `M${P(l, 40)} V${i ? `${turn} L${P(g, turn + d)} V` : ''}${H - 74}` : `M${P(20, l)} H${i ? `${fx(turn)} L${P(turn + d, g)} H` : ''}${fx(W - 190)}`; };
  const ps = CARS.map((_, i) => el('path', { d: path(i), class: 'track' }, svg));
  const gate = (at, label, a, b) => { if (narrow) { el('rect', { x: fx(b) < fx(a) ? fx(b) : fx(a), y: at - 19, width: Math.abs(b - a), height: 38, class: 'gate' }, svg); el('text', { x: fx((a + b) / 2), y: at + 6, 'text-anchor': 'middle', class: 'gt' }, svg, label); }
    else { el('rect', { x: fx(at) - 25, y: a, width: 50, height: b - a, class: 'gate' }, svg); el('text', { transform: `translate(${fx(at) + 6} ${(a + b) / 2}) rotate(-90)`, 'text-anchor': 'middle', class: 'gt' }, svg, label); } };
  gate(A, T.gate[0], narrow ? 20 : 26, narrow ? 284 : 310); gate(B, T.gate[1], narrow ? 20 : 26, narrow ? 180 : 202);
  const sign = (x, y, w, v, h = narrow ? 52 : 68) => { const g = el('g', { class: 'sign' }, svg); el('rect', { x: rtl ? fx(x) - w : x, y, width: w, height: h, fill: v === 'REVIEW' ? '#fff' : v === 'FAILED' ? '#ff3517' : '#000' }, g); const t = el('text', { x: rtl ? fx(x) - w / 2 : x + w / 2, y: y + h / 2 + (narrow ? 6 : 9), 'text-anchor': 'middle' }, g, T.state[v]); t.style.fill = v === 'BLOCKED' ? '#fff' : '#000'; if (narrow) t.style.fontSize = '17px'; };
  if (narrow) { sign(3, H - 72, 90, 'REVIEW'); sign(122, H - 72, 112, 'FAILED'); sign(270, H - 72, 120, 'BLOCKED'); } else { sign(W - 190, 26, 186, 'REVIEW'); sign(W - 190, 160, 186, 'FAILED', 110); sign(W - 190, 308, 186, 'BLOCKED', 110); }
  CARS.forEach(([n, v], i) => { const w = narrow ? 40 : 178, h = narrow ? 40 : 44, g = el('g', { class: 'car', tabindex: 0, role: 'button', 'data-v': v, 'aria-label': `${n}: ${T.state[v]}` }, svg); el('rect', { x: -w / 2, y: -h / 2, width: w, height: h, rx: h / 2 }, g); el('text', { 'text-anchor': 'middle', y: 6 }, g, narrow ? i + 1 : n);
    const b = el('g', { class: 'bub' }, g); if (!narrow) { el('path', { d: rtl ? 'M-102 -19h-154v38h154l8 -8v-22z' : 'M102 -19h154v38h-154l-8 -8v-22z' }, b); el('text', { x: rtl ? -179 : 179, y: 5, 'text-anchor': 'middle' }, b, T.done); }
    g.onclick = () => tell(i); g.onkeydown = e => { if (e.key === 'Enter' || e.key === ' ') { e.preventDefault(); tell(i); } }; cars.push({ g, b, p: ps[i], v, len: ps[i].getTotalLength() }); });
}
// each car stops at the gates it reaches; f gives its share of the way at time t (seconds)
function at(c, i, t) { const first = (narrow ? 66 : 260) / c.len, second = (narrow ? 246 : 560) / c.len, end = 1 - (narrow ? 26 : 98) / c.len, s0 = narrow ? 0 : 92 / c.len, blocked = c.v === 'BLOCKED'; t -= 1.1 + i * .18;
  const legs = blocked ? [[1, s0, first], [.55, first, first], [1.5, first, end]] : [[1, s0, first], [.55, first, first], [1, first, second], [1, second, second], [1.4, second, end]];
  if (t <= 0) return [s0, 0]; for (const [d, a, b] of legs) { if (t < d) { const k = t / d, e = k * k * (3 - 2 * k); return [a + (b - a) * e, 0]; } t -= d; } return [end, 1]; }
function place(t) { let all = true; cars.forEach((c, i) => { const [f, done] = at(c, i, t), q = c.p.getPointAtLength(f * c.len); c.g.setAttribute('transform', `translate(${q.x} ${q.y})`); c.g.classList.toggle('in', !!done); c.b.style.opacity = t < 1.1 + i * .18 ? 1 : 0; all = all && done; }); return all; }
function settle() {
  place(1e3); }
function send() { const me = ++run; if (still) { settle(); return; } const s = performance.now(); (function f(n) { if (me !== run) return; const t = (n - s) / 1000; if (!place(t)) requestAnimationFrame(f); else settle(); })(s); }
draw(); tell(3); settle(); if (!still) new IntersectionObserver((e, o) => { if (e[0].isIntersecting) { o.disconnect(); send(); } }, { threshold: .3 }).observe(yard);
$('#again').onclick = send; let last = innerWidth; addEventListener('resize', () => { if (innerWidth !== last) { last = innerWidth; run++; draw(); tell(3); settle(); } });
// hand-over, as recorded
const relay = $('#relay'), bars = [...relay.querySelectorAll('.bar')], note = $('#note'); let rr = 0;
function hand() { const me = ++rr; if (still) return; bars.forEach(b => { b.style.setProperty('--p', 0); $('span', b).style.opacity = 0; }); note.style.opacity = 0; const s = performance.now(), plan = [[0, 1.6], [3.4, 1.3], [4.9, 1.6]];
  (function f(n) { if (me !== rr) return; const t = (n - s) / 1000; bars.forEach((b, i) => { const p = Math.max(0, Math.min(1, (t - plan[i][0]) / plan[i][1])); b.style.setProperty('--p', p); $('span', b).style.opacity = p > .55 ? 1 : 0; }); note.style.opacity = t > 2.1 ? 1 : 0; if (t < 6.8) requestAnimationFrame(f); })(s); }
$('#relayAgain').onclick = hand; if (!still) new IntersectionObserver((e, o) => { if (e[0].isIntersecting) { o.disconnect(); hand(); } }, { threshold: .4 }).observe(relay);
// jail switch
const cells = $('#cells'), cnt = $('#count'); document.querySelectorAll('.sw button').forEach(b => b.onclick = () => { const open = b.dataset.open === '1'; cells.classList.toggle('open', open); cnt.textContent = open ? T.open : T.shut; document.querySelectorAll('.sw button').forEach(x => x.setAttribute('aria-pressed', x === b)); });
document.querySelectorAll('.cmd button').forEach(b => b.onclick = async () => { const t = b.previousElementSibling.textContent; try { await navigator.clipboard.writeText(t); b.textContent = T.copied; } catch { getSelection().selectAllChildren(b.previousElementSibling); } setTimeout(() => b.textContent = T.copy, 1400); });
