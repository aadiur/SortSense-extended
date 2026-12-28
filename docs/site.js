{
const $ = s => document.querySelector(s), $$ = s => [...document.querySelectorAll(s)];
const FOLDER = '<svg aria-hidden="true"><use href="#folder"/></svg>', calm = matchMedia('(prefers-reduced-motion: reduce)').matches;
const clamp = x => Math.min(1, Math.max(0, x)), part = (t, a, b) => clamp((t - a) / (b - a)), ease = x => x * x * (3 - 2 * x), go = (t, a, b) => ease(part(t, a, b)), mix = (a, b, k) => a + (b - a) * k;

/* The visitor's own system first */
const os = /Linux|X11/.test(navigator.userAgent) && !/Android/.test(navigator.userAgent) ? 'ubuntu' : 'win';
$$('.get').forEach(a => {
  a.classList.toggle('mine', a.dataset.os === os);
  a.addEventListener('click', () => { const t = a.querySelector('small'); a.classList.add('off'); t.textContent = 'Starting download'; setTimeout(() => { a.classList.remove('off'); t.textContent = 'Download for'; }, 3500); });
});

/* ---- light and dark: the new look spreads from the button, as in the app ---- */
const html = document.documentElement;
$('#look').onclick = e => {
  const next = html.dataset.theme === 'light' ? 'dark' : 'light', x = e.clientX || innerWidth - 60, y = e.clientY || 34, place = `at ${x}px ${y}px`;
  const set = () => { html.dataset.theme = next; try { localStorage.sortsenseLook = next; } catch {} };
  if (!document.startViewTransition || calm) return set();
  const radius = Math.hypot(Math.max(x, innerWidth - x), Math.max(y, innerHeight - y));
  document.startViewTransition(set).ready.then(() => html.animate({clipPath: [`circle(0 ${place})`, `circle(${radius}px ${place})`]}, {duration: 520, easing: 'cubic-bezier(.76,0,.24,1)', pseudoElement: '::view-transition-new(root)'}), () => {});
};

/* ---- the film: every frame is worked out from the time, so it can be paused and moved through ---- */
const FILES = [
  ['DOC-WA0012.pdf', 'Electricity_Bill_September_2026.pdf', 'Finance'], ['LDUR (1).pptx', 'LDUR.pptx', 'Education'],
  ['7012807890.pdf', 'Train_Ticket_2026-12-31.pdf', 'Travel'], ['scan_003.pdf', 'Lipid_Profile_July_2026.pdf', 'Medical'], ['x7.docx', 'Pepper_Rasam.docx', 'Personal']];
const SHELF = ['Education', 'Finance', 'Travel', 'Medical', 'Work', 'Personal'], END = 26;
const CHAPTERS = [['Save', 0, 'New files land in Downloads with names that tell you nothing.'], ['Read', 4, 'SortSense opens the file and finds the words that matter.'], ['Name', 9.2, 'A useless name becomes one you can search for.'],
  ['File', 13, 'It moves to the right folder, and the rest follow.'], ['Undo', 20, 'Changed your mind? One click puts it back.']];
const stage = $('#stage'), world = $('#world'), film = $('.film'), doc = $('#doc'), marks = $$('#doc mark'), found = $$('#found span'), note = $('#note'), mouse = $('#mouse'), name = $('#name');
const kind = f => f.split('.').pop().toUpperCase().replace('PPTX', 'PPT').replace('DOCX', 'DOC');
$('#rows').innerHTML = FILES.map(f => `<li><span class="kind">${kind(f[0])}</span>${f[0]}</li>`).join('');
$('#shelf').innerHTML = SHELF.map(f => `<div>${FOLDER}<span>${f}</span></div>`).join('');
$('#fly').innerHTML = FILES.map(f => `<b>${f[1]}</b>`).join('');
$('#arcs').innerHTML = FILES.map(() => '<path pathLength="1"/>').join('');
$('#chapters').innerHTML = CHAPTERS.map((c, i) => `<button data-c="${i}">${c[0]}<i></i></button>`).join('');
const rows = $$('#rows li'), shelf = $$('#shelf div'), fly = $$('#fly b'), arcs = $$('#arcs path'), bars = $$('#chapters button');
const MID = [860, 320];
let tall = false, W = 0, Hh = 0, routes = [];
const slot = i => { const n = SHELF.indexOf(FILES[i][2]), c = n % 3, r = Math.floor(n / 3); return tall ? [203 + c * 187, 705 + r * 215] : [1093 + c * 187, 135 + r * 215]; };
const rowAt = i => [270, 187 + i * 54];
const bend = (a, b) => [a, tall && Math.abs(a[1] - b[1]) > 200 ? [Math.max(a[0], b[0]) + 90, (a[1] + b[1]) / 2] : [(a[0] + b[0]) / 2, Math.min(a[1], b[1]) - 190], b];
const along = ([a, c, b], k) => [0, 1].map(i => (1 - k) ** 2 * a[i] + 2 * k * (1 - k) * c[i] + k * k * b[i]);
function measure() {
  tall = innerWidth <= 640; W = stage.clientWidth; Hh = stage.clientHeight;
  routes = FILES.map((_, i) => bend(i ? rowAt(i) : MID, slot(i)));
  arcs.forEach((p, i) => p.setAttribute('d', `M${routes[i][0]}Q${routes[i][1]} ${routes[i][2]}`));
  frame(now);
}
/* what the camera looks at: [from, until it has arrived, x, y, width, height] */
const shots = () => tall
  ? [[0, 0, 20, 40, 740, 560], [4, 5.4, 640, 70, 680, 700], [9, 9.8, 560, 170, 600, 480], [13, 14.2, 10, 40, 960, 1060], [20, 21, 20, 40, 740, 560], [22.6, 23.4, 10, 40, 960, 1060], [24.2, 25, 20, 40, 740, 560]]
  : [[0, 0, 0, 40, 780, 560], [4, 5.4, 620, 60, 800, 510], [9, 9.8, 440, 84, 840, 522], [13, 14.2, 10, 10, 1580, 610], [20, 21, 0, 60, 800, 530], [22.3, 23.2, 10, 10, 1580, 610]];
function camera(t) {
  let v;
  for (const [a, b, x, y, w, h] of shots()) { if (t < a) break; const s = Math.min(W / w, Hh / h), n = [x + w / 2, y + h / 2, s], k = b > a ? go(t, a, b) : 1; v = v ? v.map((o, i) => mix(o, n[i], k)) : n; }
  world.style.transform = `translate(${W / 2 - v[0] * v[2]}px,${Hh / 2 - v[1] * v[2]}px) scale(${v[2]})`;
}
const typed = (s, k) => s.slice(0, Math.round(s.length * k));
function frame(t) {
  camera(t);
  rows.forEach((r, i) => {
    const come = go(t, .3 + i * .55, .8 + i * .55), leave = i ? go(t, 16.1 + i * .7, 16.4 + i * .7) : go(t, 4, 4.4) - go(t, 24, 24.3);
    r.style.opacity = come * (1 - leave); r.style.transform = `translateX(${(1 - come) * -40}px)`;
  });
  // the bill: out of its row, into the middle, along the line into the folder, and back again
  const up = go(t, 4.1, 5.4), off = go(t, 14.7, 15.9), back = go(t, 22.4, 24.1);
  let p = [mix(rowAt(0)[0], MID[0], up), mix(rowAt(0)[1], MID[1], up)], size = mix(.1, 1, up);
  if (off) { p = along(routes[0], off); size = mix(1, .16, off); }
  if (back) { p = along([slot(0), bend(rowAt(0), slot(0))[1], rowAt(0)], back); size = mix(.16, .1, back) + .28 * Math.sin(Math.PI * back); }
  doc.style.transform = `translate(${p[0]}px,${p[1]}px) scale(${size}) rotate(${mix(-4, 0, up) + Math.sin(off * Math.PI) * 9 - Math.sin(back * Math.PI) * 9}deg)`;
  doc.style.opacity = t < 4.1 || t > 24.1 || off === 1 && !back ? 0 : 1;
  const scan = part(t, 5.6, 8.2);
  $('.beam').style.cssText = `transform:translateY(${mix(-74, 430, scan)}px);opacity:${scan > 0 && scan < 1 ? 1 : 0}`;
  marks.forEach((m, i) => m.style.setProperty('--w', 100 * go(t, 6 + i * .45, 6.4 + i * .45) + '%'));
  found.forEach((f, i) => { const k = go(t, 6.4 + i * .6, 6.9 + i * .6) * (1 - go(t, 8.9, 9.3)); f.style.opacity = k; f.style.transform = `translateX(${(1 - k) * -26}px)`; });
  const tag = go(t, 9.2, 9.8) * (1 - go(t, 14.2, 14.6)); name.style.opacity = tag; name.style.transform = `translateY(${(1 - tag) * 24}px)`;
  name.children[0].style.setProperty('--w', 100 * go(t, 10, 10.4) + '%'); name.children[1].textContent = typed(FILES[0][1], part(t, 10.5, 12.2));
  $('#shelf').style.opacity = go(t, 12.9, 13.6) - go(t, 20, 20.6) + go(t, 22.2, 22.9);
  // the others
  FILES.forEach((_, i) => {
    const start = i ? 16.1 + i * .7 : 14.7, k = i ? go(t, start, start + 1.1) : off, drawn = go(t, start - .7, start), gone = go(t, start + 1, start + 1.7);
    arcs[i].style.strokeDashoffset = 1 - drawn; arcs[i].style.opacity = drawn * (1 - gone);
    if (i) { const q = along(routes[i], k); fly[i].style.transform = `translate(${q[0]}px,${q[1]}px) translate(-50%,-50%) scale(${1 - .5 * k})`; fly[i].style.opacity = k > 0 && k < 1 ? 1 : 0; } else fly[0].style.opacity = 0;
    const n = SHELF.indexOf(FILES[i][2]), in_ = part(t, start + (i ? 1 : 1.1), start + 1.6), has = in_ > 0 && !(i === 0 && t > 22.4);
    shelf[n].className = has ? 'has' : ''; shelf[n].style.transform = `scale(${1 + .1 * Math.sin(Math.PI * in_)})`; shelf[n].querySelector('svg').style.opacity = has ? 1 : .62;
  });
  shelf[4].querySelector('svg').style.opacity = .62;
  const told = go(t, 20.6, 21.1) * (1 - go(t, 22.5, 22.9)); note.style.opacity = told; note.style.transform = `translateY(${(1 - told) * 30}px)`;
  const reach = go(t, 21, 22), press = part(t, 22.05, 22.3); mouse.style.opacity = go(t, 21, 21.2) * (1 - go(t, 22.6, 23)); mouse.style.transform = `translate(${mix(520, 668, reach)}px,${mix(220, 462, reach)}px) scale(${1 - .18 * Math.sin(Math.PI * press)})`;
  note.lastElementChild.style.transform = `scale(${1 - .1 * Math.sin(Math.PI * press)})`;
  const c = CHAPTERS.findLastIndex(c => t >= c[1]);
  bars.forEach((b, i) => { b.className = i === c ? 'at' : ''; b.lastElementChild.style.setProperty('--w', 100 * part(t, CHAPTERS[i][1], CHAPTERS[i + 1]?.[1] ?? END) + '%'); });
  if ($('#say').textContent !== CHAPTERS[c][2]) $('#say').textContent = CHAPTERS[c][2];
  $('#ring').style.strokeDashoffset = 1 - t / END;
}
/* quiet clicks, made here instead of loaded; on from the start, but browsers keep a page silent until its first click or key */
let audio = null, sound = true;
try { audio = new AudioContext(); } catch { /* no sound here */ }
const unhush = () => { if (sound && audio?.state === 'suspended') audio.resume(); };
for (const e of ['pointerdown', 'pointerup', 'click', 'keydown']) addEventListener(e, unhush, true);
const CUES = [...FILES.map((_, i) => [.4 + i * .55, 520, .05]), [4.2, 300, .16], [6.1, 760, .06], [6.6, 840, .06], [7.1, 920, .06], [10.1, 240, .1], ...Array.from({length: 9}, (_, i) => [10.6 + i * .18, 1400 + i % 3 * 120, .02]), [12.3, 1040, .2], [15.8, 660, .22],
  ...[1, 2, 3, 4].map(i => [17.1 + i * .7, 660 + i * 70, .16]), [20.7, 880, .16], [22.1, 1300, .03], [24, 440, .2]];
function beep(freq, long) {
  if (audio?.state !== 'running') return;
  const o = audio.createOscillator(), g = audio.createGain(), t = audio.currentTime; o.type = 'sine'; o.frequency.value = freq;
  g.gain.setValueAtTime(0, t); g.gain.linearRampToValueAtTime(.09, t + .008); g.gain.exponentialRampToValueAtTime(.0001, t + long + .08); o.connect(g).connect(audio.destination); o.start(t); o.stop(t + long + .1);
}
let now = calm ? 8.6 : 0, playing = false, wanted = !calm, last = 0, seen = false;
function tick(ts) {
  if (!playing) return;
  const was = now; now += Math.min(.1, (ts - last) / 1000); last = ts;
  if (sound) for (const [at, f, l] of CUES) if (at > was && at <= now) beep(f, l);
  if (now >= END) now = 0;
  frame(now); requestAnimationFrame(tick);
}
function run() {
  const on = wanted && seen && !document.hidden; film.classList.toggle('playing', wanted); $('#play').ariaLabel = wanted ? 'Pause' : 'Play';
  if (on && !playing) { playing = true; requestAnimationFrame(ts => { last = ts; tick(ts); }); } else if (!on) playing = false;
}
$('#play').onclick = () => { wanted = !wanted; run(); };
$('#chapters').onclick = e => { const b = e.target.closest('button'); if (!b) return; now = CHAPTERS[b.dataset.c][1] + .01; frame(now); wanted = true; run(); };
$('#sound').onclick = e => { sound = !sound; e.currentTarget.ariaPressed = sound; if (sound) audio?.resume().then(() => beep(880, .1)); };
const watchStage = new IntersectionObserver(([e]) => { seen = e.isIntersecting; run(); }, {threshold: .15}); watchStage.observe(stage);
document.addEventListener('visibilitychange', run);
new ResizeObserver(measure).observe(stage);

/* ---- the workflow ---- */
/* id: [title, text, desktop column/row, phone column/row, class] */
const NODES = {
  you: ['You say it', '“Put COA files in Education”', 2, 1, 2, 2], rules: ['Your rules', 'kept in your order', 3, 1, 2, 3],
  file: ['New download', 'browser, WhatsApp, any saved file', 1, 2, 1, 1], read: ['Read', 'text, slides, scans and photos', 2, 2, 1, 2], know: ['Understand', 'what it is, about what, from when', 3, 2, 1, 3],
  pick: ['Choose a folder', 'rules first, then folders you have', 4, 2, 1, 4, 'key'], move: ['Rename and move', 'never overwrites a file', 5, 2, 1, 6], home: ['Your folders', 'on your own disk', 6, 2, 1, 7, 'end'],
  ask: ['Review', 'you pick the folder', 4, 3, 2, 5], log: ['History', 'every move, with Undo', 6, 3, 2, 7]};
/* from, to, desktop sides, phone sides ('b.8' = bottom, 80% along) */
const EDGES = {fr: ['file', 'read', 'r l', 'b t'], rk: ['read', 'know', 'r l', 'b t'], kp: ['know', 'pick', 'r l', 'b t'], pm: ['pick', 'move', 'r l', 'b.3 t.3'], mh: ['move', 'home', 'r l', 'b t'],
  yr: ['you', 'rules', 'r l', 'b t'], rp: ['rules', 'pick', 'r t', 'b r'], pa: ['pick', 'ask', 'b t', 'b.8 l'], am: ['ask', 'move', 'r b', 'b r'], hl: ['home', 'log', 'b t', 'r l'], lf: ['log', 'file', 'under', 'round']};
/* the whole story, told again and again: what moves together, and what is said about it */
const STORY = [[['fr'], 'You download a file. SortSense waits until it is complete.'], [['rk', 'yr'], 'It reads the text inside, even in slides, scans and photos.'], [['kp', 'rp'], 'It works out what the file is. If you wrote a rule for it, the rule wins.'],
  [['pm'], 'It is clear where this one goes, so nobody has to click anything.'], [['mh'], 'The file gets its new name and moves to its folder.'], [['hl'], 'The move is saved in History.'], [['lf'], 'Click Undo there, and the file goes back with its old name.'],
  [['fr', 'rk', 'kp'], 'Now a file arrives that doesn’t say what it is.'], [['pa'], 'SortSense leaves it where it is and asks you.'], [['am', 'mh'], 'You choose a folder, and it is filed.']];
const map = $('#map'), lines = $('#lines'), SVG = (t, a) => { const e = document.createElementNS('http://www.w3.org/2000/svg', t); for (const k in a) e.setAttribute(k, a[k]); return e; };
const node = {}, edge = {};
for (const [id, n] of Object.entries(NODES)) { const d = document.createElement('div'); d.className = 'node ' + (n[6] || ''); d.innerHTML = `${n[6] === 'end' ? FOLDER : ''}<b>${n[0]}</b>${n[1]}`; map.append(d); node[id] = d; }
for (const id in EDGES) { const g = SVG('g', {}), l = SVG('path', {class: 'l'}), tip = SVG('polygon', {points: '0,-5.5 10,0 0,5.5'}); g.append(l, tip); lines.append(g); edge[id] = {l, tip, g}; }
const label = SVG('text', {'text-anchor': 'middle'}); label.textContent = 'Undo puts it back'; lines.append(label);
const packets = ['pk', 'pk slip'].map(c => { const g = SVG('g', {class: c}); g.append(SVG('path', {d: c === 'pk' ? 'M-9-12H4L10-6V12H-9Z' : 'M-14-10H14V8H-4L-9 13V8H-14Z'}), SVG('path', {d: c === 'pk' ? 'M-5-3H6M-5 2H6M-5 7H2' : 'M-9-4H9M-9 2H4'})); g.style.opacity = 0; lines.append(g); return g; });
function rounded(pts) {
  let d = `M${pts[0]}`;
  for (let i = 1; i < pts.length - 1; i++) { const [a, b, c] = [pts[i - 1], pts[i], pts[i + 1]], cut = (p, q) => { const L = Math.hypot(q[0] - p[0], q[1] - p[1]) || 1, r = Math.min(14, L / 2) / L; return [p[0] + (q[0] - p[0]) * r, p[1] + (q[1] - p[1]) * r]; }; d += `L${cut(b, a)}Q${b} ${cut(b, c)}`; }
  return d + `L${pts.at(-1)}`;
}
function layout() {
  const small = innerWidth <= 900;
  for (const id in NODES) { const n = NODES[id]; node[id].style.gridColumn = n[small ? 4 : 2]; node[id].style.gridRow = n[small ? 5 : 3]; }
  const o = map.getBoundingClientRect(), box = id => { const r = node[id].getBoundingClientRect(); return {x: r.left - o.left, y: r.top - o.top, w: r.width, h: r.height}; };
  for (const id in EDGES) {
    const [a, b, big, phone] = EDGES[id], A = box(a), B = box(b), sides = (small ? phone : big).split(' ');
    const at = (r, s) => { const f = +('0' + s.slice(1)) || .5; return {r: [r.x + r.w, r.y + r.h * f], l: [r.x, r.y + r.h * f], t: [r.x + r.w * f, r.y], b: [r.x + r.w * f, r.y + r.h]}[s[0]]; };
    let pts;
    if (sides[0] === 'under') { const s = at(A, 'b'), e = at(B, 'b'), y = o.height - 6; pts = [s, [s[0], y], [e[0], y], [e[0], e[1] + 11]]; label.setAttribute('x', (s[0] + e[0]) / 2); label.setAttribute('y', y - 10); }
    else if (sides[0] === 'round') { const s = at(A, 'r'), e = at(B, 'r'), x = o.width - 5; pts = [s, [x, s[1]], [x, e[1]], [e[0] + 11, e[1]]]; label.setAttribute('x', (e[0] + x) / 2 + 4); label.setAttribute('y', e[1] - 10); }
    else {
      const s = at(A, sides[0]), e = at(B, sides[1]), h = 'rl'.includes(sides[0][0]), k = 'rl'.includes(sides[1][0]);
      const stop = {l: [-11, 0], r: [11, 0], t: [0, -11], b: [0, 11]}[sides[1][0]], end = [e[0] + stop[0], e[1] + stop[1]];
      pts = h && !k ? [s, [e[0], s[1]], end] : !h && k ? [s, [s[0], e[1]], end] : h ? [s, [(s[0] + end[0]) / 2, s[1]], [(s[0] + end[0]) / 2, end[1]], end] : [s, [s[0], (s[1] + end[1]) / 2], [end[0], (s[1] + end[1]) / 2], end];
    }
    const [p, q] = pts.slice(-2), turn = Math.atan2(q[1] - p[1], q[0] - p[0]) * 180 / Math.PI;
    edge[id].l.setAttribute('d', rounded(pts)); edge[id].tip.setAttribute('transform', `translate(${q}) rotate(${turn})`); edge[id].len = edge[id].l.getTotalLength();
  }
}
/* steps with 'yr' or 'rp' move two things side by side; the others are walked one line after another */
let step = 0, leg = 0, into = 0, rest = 0;
const pair = () => STORY[step][0].some(e => e === 'yr' || e === 'rp'), moving = () => pair() ? STORY[step][0] : [STORY[step][0][leg]];
function mark(ids) { for (const id in node) node[id].classList.toggle('now', ids.includes(id)); }
function show() { $('#route').textContent = STORY[step][1]; light(); }
function light() { const on = moving(); for (const id in edge) edge[id].g.classList.toggle('on', on.includes(id)); mark(on.map(e => EDGES[e][0])); place(); }
function place() {
  const on = moving();
  packets.forEach((g, i) => { const e = on[i] && edge[on[i]]; g.style.opacity = e && !(rest > 0 && into === 0) ? 1 : 0; if (e) { const q = e.l.getPointAtLength(e.len * ease(clamp(into))); g.setAttribute('transform', `translate(${q.x},${q.y})`); } });
}
let mapOn = false, before = 0;
function travel(ts) {
  if (!mapOn) return;
  const dt = Math.min(.1, (ts - before) / 1000); before = ts;
  if (rest > 0) { rest -= dt; if (rest <= 0 && into >= 1) { into = 0; step = (step + 1) % STORY.length; leg = 0; show(); } }
  else {
    into += dt / Math.min(2.4, Math.max(1, Math.max(...moving().map(e => edge[e].len)) / 260));
    if (into >= 1) { mark(moving().map(e => EDGES[e][1])); if (!pair() && leg < STORY[step][0].length - 1) { leg++; into = 0; light(); } else { into = 1; rest = 1.5; } }
  }
  place(); requestAnimationFrame(travel);
}
layout(); if (calm) $('#route').textContent = 'Your rules decide first. A clear match is named and moved without a click, a file with no clue waits for you, and any move can be undone.'; else show(); new ResizeObserver(layout).observe(map); document.fonts?.ready.then(layout);
if (!calm) { const watchMap = new IntersectionObserver(([e]) => { const was = mapOn; mapOn = e.isIntersecting; if (mapOn && !was) requestAnimationFrame(ts => { before = ts; travel(ts); }); }); watchMap.observe(map); }

/* ---- rules, one after another: each is typed, its folders fill, and it makes room for the next ---- */
const RULES = [
  ['Put electricity bills in Bills by year', 'Bills', {2025: ['Electricity_Bill_December_2025.pdf'], 2026: ['Electricity_Bill_September_2026.pdf', 'Electricity_Bill_October_2026.pdf']}],
  ['Put lecture notes in College by subject', 'College', {'Computer Architecture': ['Computer_Architecture_Lecture_Notes.pptx'], 'Operating Systems': ['Operating_Systems_Lecture_Notes.pdf']}],
  ['Keep medical reports in Health by year', 'Health', {2025: ['Blood_Test_March_2025.pdf'], 2026: ['Thyroid_Test_May_2026.pdf', 'Lipid_Profile_July_2026.pdf']}],
  ['Put train tickets in Trips by year', 'Trips', {2025: ['Train_Ticket_2025-08-14.pdf'], 2026: ['Train_Ticket_2026-12-31.pdf']}]];
const rule = $('.rule'), typing = $('#typed'), tree = $('.tree'), wait = ms => new Promise(r => setTimeout(r, ms));
let ruleSeen = false, wake = () => {};
const inView = () => ruleSeen ? null : new Promise(r => wake = r);
async function tellRules() {
  for (let i = 0; ; i = (i + 1) % RULES.length) {
    const [text, folder, inside] = RULES[i];
    await inView();
    tree.innerHTML = `<li class="dir">${FOLDER}${folder}<ul>${Object.entries(inside).map(([sub, names]) => `<li>${sub}<ul>${names.map(n => `<li>${n}</li>`).join('')}</ul></li>`).join('')}</ul></li>`;
    $$('.tree li').forEach((li, n) => li.style.transitionDelay = n * .13 + 's');
    for (let n = 1; n <= text.length; n++) { typing.textContent = text.slice(0, n); await wait(38); }
    await wait(250); rule.classList.remove('wait');
    await wait(4200); await inView();
    $$('.tree li').forEach(li => li.style.transitionDelay = '0s'); rule.classList.add('wait');
    await wait(450); typing.textContent = '';
  }
}
if (!calm) {
  rule.classList.add('wait'); typing.textContent = '';
  const watchRule = new IntersectionObserver(([e]) => { ruleSeen = e.isIntersecting; if (ruleSeen) wake(); }, {threshold: .35}); watchRule.observe(rule);
  tellRules();
}

/* ---- the local AI switch ---- */
const aiSwitch = $('#aiswitch'), aiSay = on => { aiSwitch.ariaChecked = on; $('.ask').classList.toggle('on', on); $('#aisay').textContent = on ? 'Your AI is asked only about unclear files. SortSense uses the answer only if the AI is at least as sure as it is.' : 'This is off until you turn it on in Preferences.'; };
aiSwitch.onclick = () => aiSay(aiSwitch.ariaChecked !== 'true'); aiSay(false);
$('#copy').onclick = async e => { const b = e.currentTarget; try { await navigator.clipboard.writeText('sudo apt install ./SortSense.deb'); b.textContent = 'Copied'; } catch { getSelection().selectAllChildren($('.cmd code')); b.textContent = 'Selected'; } setTimeout(() => b.textContent = 'Copy', 1600); };
window.filmAt = t => { wanted = false; run(); now = t; frame(t); };
}
