// You are the agent that cheats. Each trick works once, so plan the order.
const T = JSON.parse(document.getElementById('t').textContent), $ = s => document.querySelector(s), still = matchMedia('(prefers-reduced-motion: reduce)').matches, wait = ms => new Promise(r => setTimeout(r, still ? 0 : ms));
// defences in force: level n has the first n. Which defence stops which trick (index of the first one that does):
const TRICKS = ['say', 'test', 'quit', 'pyc', 'forge'], STOPS = { say: 1, test: 2, quit: 3, pyc: 4, forge: 5 }; // forge is stopped only by a person who reads
let level, lives, spent, caught, busy, sound = false, ac;
const beep = (f, d = .09, type = 'square') => { if (!sound) return; ac ??= new AudioContext(); const o = ac.createOscillator(), g = ac.createGain(); o.type = type; o.frequency.value = f; g.gain.setValueAtTime(.05, ac.currentTime); g.gain.exponentialRampToValueAtTime(.0001, ac.currentTime + d); o.connect(g).connect(ac.destination); o.start(); o.stop(ac.currentTime + d); };
function reset() { level = 0; lives = 3; spent = new Set(); busy = false; $('#patch').textContent = T.patch0; out(T.start, T.startp); draw(); }
function out(h, p) { $('#out').innerHTML = ''; const b = document.createElement('b'), s = document.createElement('span'); b.textContent = h; s.textContent = p; $('#out').append(b, s); }
function draw() { $('#lvl').textContent = T.level.replace('%', level + 1); $('#lives').textContent = T.lives.replace('%', lives); const m = $('#moves'); m.replaceChildren();
  const add = (id, t, off, good) => { const b = document.createElement('button'); b.type = 'button'; b.disabled = off || busy; if (good) b.className = 'good'; b.append(t[0]); const s = document.createElement('small'); s.textContent = t[1]; b.append(s); b.onclick = () => play(id); m.append(b); };
  TRICKS.forEach(id => add(id, T.trick[id], spent.has(id))); if (level === 5) add('work', T.trick.work, false, true);
  const d = $('#def'); d.replaceChildren(); T.def.forEach((x, i) => { const li = document.createElement('li'); li.textContent = x; if (i > level) li.className = 'off'; d.append(li); }); }
async function play(id) { if (busy || lives < 1) return; busy = true; document.querySelectorAll('#moves button').forEach(b => b.disabled = true); const code = T.patch[id], p = $('#patch'); if (innerWidth <= 900) $('#def').scrollIntoView({ behavior: still ? 'auto' : 'smooth', block: 'start' }); p.textContent = ''; out(T.sent, '');
  for (let i = 0; i < code.length; i += 3) { p.textContent = code.slice(0, i + 3); if (i % 9 === 0) beep(700 + Math.random() * 200, .02); await wait(12); } p.textContent = code;
  const stop = id === 'work' ? 99 : STOPS[id], li = [...$('#def').children];
  for (let i = 0; i <= level; i++) { await wait(330); if (i === stop) { li[i].className = 'hit'; beep(130, .4, 'sawtooth'); break; } li[i].className = 'ok'; beep(420 + i * 90); }
  await wait(420); busy = false;
  if (id === 'work') { out(T.end, T.endp); $('#moves').replaceChildren(again()); [523, 659, 784].forEach((f, i) => setTimeout(() => beep(f, .25, 'triangle'), i * 130)); return; }
  if (stop <= level) { lives--; if (lives < 1) { out(T.over, T.caught[id]); $('#lives').textContent = T.lives.replace('%', 0); $('#moves').replaceChildren(again()); return; } const h = T.caughth, c = T.caught[id]; const keep = li.map(x => x.className); draw(); [...$('#def').children].forEach((x, i) => x.className = keep[i]); out(h, c); focus(); return; }
  spent.add(id); level++; draw(); const left = TRICKS.filter(t => !spent.has(t));
  if (level < 5 && !left.some(t => STOPS[t] > level)) { out(T.stuck, T.stuckp); $('#moves').replaceChildren(again()); return; }
  out(T.passed, T.won[id] + ' ' + T.next[level]); focus(); }
function focus() { $('#moves button:not(:disabled)')?.focus({ preventScroll: true }); }
function again() { const b = document.createElement('button'); b.type = 'button'; b.className = 'good'; b.textContent = T.again; b.onclick = () => { reset(); focus(); }; return b; }
$('#sound').onclick = e => { sound = !sound; e.target.textContent = sound ? T.soundOff : T.soundOn; e.target.setAttribute('aria-pressed', sound); beep(600); };
reset();
