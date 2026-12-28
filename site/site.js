{
const $ = s => document.querySelector(s), $$ = s => [...document.querySelectorAll(s)];
const FOLDER = '<svg aria-hidden="true"><use href="#folder"/></svg>', calm = matchMedia('(prefers-reduced-motion: reduce)').matches;
const clamp = x => Math.min(1, Math.max(0, x)), part = (t, a, b) => clamp((t - a) / (b - a)), ease = x => x * x * (3 - 2 * x), go = (t, a, b) => ease(part(t, a, b)), mix = (a, b, k) => a + (b - a) * k;

/* The visitor's own system first */
if (/Linux|X11/.test(navigator.userAgent) && !/Android/.test(navigator.userAgent)) {
  const a = $('#get'), b = $('#other'); [a.href, b.href] = [b.href, a.href];
  a.querySelector('b').textContent = 'Download for Ubuntu'; b.textContent = 'or get it for Windows';
}

/* ---- the film: every frame is worked out from the time, so it can be paused and moved through ---- */
const FILES = [
  ['DOC-WA0012.pdf', 'Electricity_Bill_September_2026.pdf', 'Finance'], ['LDUR (1).pptx', 'LDUR.pptx', 'Education'],
  ['7012807890.pdf', 'Train_Ticket_2026-12-31.pdf', 'Travel'], ['scan_003.pdf', 'Lipid_Profile_July_2026.pdf', 'Medical'], ['x7.docx', 'Pepper_Rasam.docx', 'Personal']];
const SHELF = ['Education', 'Finance', 'Travel', 'Medical', 'Work', 'Personal'], END = 26;
const CHAPTERS = [['Save', 0, 'Files arrive with names that say nothing.'], ['Read', 4, 'SortSense opens the new file and reads what is in it.'], ['Name', 9.2, 'It gets a name you can search for.'],
  ['File', 13, 'It goes into the right folder. The others follow.'], ['Undo', 20, 'Not where you want it? One click puts it back.']];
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
  $('#shelf').style.opacity = 1 - .88 * go(t, 5, 5.8) * (1 - go(t, 12.9, 13.6));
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
/* quiet clicks, made here instead of loaded, and only when asked for */
let audio = null, sound = false;
const CUES = [...FILES.map((_, i) => [.4 + i * .55, 520, .05]), [4.2, 300, .16], [6.1, 760, .06], [6.6, 840, .06], [7.1, 920, .06], [10.1, 240, .1], ...Array.from({length: 9}, (_, i) => [10.6 + i * .18, 1400 + i % 3 * 120, .02]), [12.3, 1040, .2], [15.8, 660, .22],
  ...[1, 2, 3, 4].map(i => [17.1 + i * .7, 660 + i * 70, .16]), [20.7, 880, .16], [22.1, 1300, .03], [24, 440, .2]];
function beep(freq, long) {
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
$('#sound').onclick = e => { sound = !sound; e.currentTarget.ariaPressed = sound; if (sound) { audio ??= new AudioContext(); audio.resume(); beep(880, .1); } };
const watchStage = new IntersectionObserver(([e]) => { seen = e.isIntersecting; run(); }, {threshold: .15}); watchStage.observe(stage);
document.addEventListener('visibilitychange', run);
new ResizeObserver(measure).observe(stage);

/* ---- pick a messy file: texts and results as the app gave them ---- */
const TRY = [
  ['LDUR (1).pptx', ['LDUR and STUR', 'LDUR X9, [X22, #64]', 'Load register from memory address', 'Base register plus offset'], /LDUR|STUR|Load register|memory address|offset/g, 'LDUR.pptx', 'Education', 'It knows six computer architecture terms in here, from “ldur” to “memory address”.'],
  ['7012807890.pdf', ['IRCTC', 'Electronic Reservation Slip', 'PNR 7012807890', 'Date of journey 31-12-2026', 'Passenger Meena V'], /Electronic Reservation Slip|PNR|Date of journey|Passenger/g, 'Train_Ticket_2026-12-31.pdf', 'Travel', 'A reservation slip with a PNR, a passenger and a date of journey is a train ticket.'],
  ['a8f31c92.pdf', ['ACME Labs Pvt Ltd', 'TAX INVOICE', 'Invoice No: INV-9842', 'Bill to: Kite Studio', 'Invoice date 12 March 2026'], /TAX INVOICE|Invoice No|Bill to|Invoice date/g, 'ACME_Labs_Tax_Invoice_INV-9842_March_2026.pdf', 'Finance', 'The sender, number and date for the name all come from the invoice itself.'],
  ['scan_003.pdf', ['City Diagnostics', 'Lipid Profile', 'Patient Name: Meena V', 'Total cholesterol 212 mg/dL', 'Sample collected 2 July 2026'], /Lipid Profile|Patient Name|Sample collected/g, 'Lipid_Profile_July_2026.pdf', 'Medical', 'A lipid profile with a patient and a sample date is a medical report.'],
  ['fwd2.docx', ['Goa beach trip', 'Rent scooters', 'Baga on day one', 'Fort Aguada at sunset', 'Seafood shack'], /Goa|beach|trip|Fort/g, 'Goa_Beach_Trip.docx', 'Travel', 'No form, no ticket number. The words together are about a trip.'],
  ['hd.docx', ['कबीर के दोहे', 'कक्षा 10 हिंदी', 'निम्नलिखित प्रश्नों के उत्तर दीजिए'], /कक्षा|प्रश्नों|उत्तर/g, 'कबीर_के_दोहे.docx', 'Education', 'Words for “class”, “questions” and “answer” make it school work, in Hindi too.']];
const files = $('#files');
files.innerHTML = TRY.map((f, i) => `<button role="radio" data-i="${i}"><span class="kind">${kind(f[0])}</span>${f[0]}</button>`).join('');
function pick(i, focus) {
  const [old, lines, words, fresh, folder, why] = TRY[i];
  [...files.children].forEach((b, n) => { b.ariaChecked = n === i; b.tabIndex = n === i ? 0 : -1; if (focus && n === i) b.focus(); });
  $('#page').innerHTML = lines.map(l => `<p>${l.replace(words, '<mark>$&</mark>')}</p>`).join('');
  $('#result').innerHTML = `${FOLDER}<div>Goes to <b>${folder}</b></div><h3>${fresh.replace(/_/g, '_<wbr>')}</h3><div class="was">was ${old}</div><p class="why">${why}</p>`;
}
files.onclick = e => { const b = e.target.closest('button'); if (b) pick(+b.dataset.i); };
files.onkeydown = e => { const d = {ArrowDown: 1, ArrowRight: 1, ArrowUp: -1, ArrowLeft: -1}[e.key]; if (d) { e.preventDefault(); pick((+document.activeElement.dataset.i + d + TRY.length) % TRY.length, true); } };
pick(0);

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
const ROUTES = [['A new file', ['fr', 'rk', 'kp', 'pm', 'mh'], 'SortSense waits until the download has finished, reads it, works out what it is, and moves it under a proper name. No click needed.'],
  ['A rule of yours', ['yr', 'rp', 'pm', 'mh'], 'Say what you want in your own words. Your rules are checked before anything else, and you can preview them on your files first.'],
  ['No clue', ['fr', 'rk', 'kp', 'pa', 'am', 'mh'], 'When nothing in a file says where it belongs, it stays where it is and waits in Review until you pick a folder.'],
  ['Undo', ['mh', 'hl', 'lf'], 'Every move is written down. Undo puts the file back where it was, under its old name, and SortSense then leaves it alone.']];
const map = $('#map'), lines = $('#lines'), SVG = (t, a) => { const e = document.createElementNS('http://www.w3.org/2000/svg', t); for (const k in a) e.setAttribute(k, a[k]); return e; };
const node = {}, edge = {};
for (const [id, n] of Object.entries(NODES)) { const d = document.createElement('div'); d.className = 'node ' + (n[6] || ''); d.innerHTML = `${n[6] === 'end' ? FOLDER : ''}<b>${n[0]}</b>${n[1]}`; map.append(d); node[id] = d; }
for (const id in EDGES) { const g = SVG('g', {}), l = SVG('path', {class: 'l'}), tip = SVG('polygon', {points: '0,-5.5 10,0 0,5.5'}); g.append(l, tip); lines.append(g); edge[id] = {l, tip}; }
const label = SVG('text', {'text-anchor': 'middle'}); label.textContent = 'Undo puts it back'; lines.append(label);
const packet = SVG('g', {}); packet.append(SVG('path', {class: 'pk', d: 'M-9-12H4L10-6V12H-9Z'}), SVG('path', {class: 'pk2', d: 'M-5-3H6M-5 2H6M-5 7H2'})); lines.append(packet);
let route = 0;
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
  slide();
}
const routesBox = $('#routes'); routesBox.insertAdjacentHTML('beforeend', ROUTES.map((r, i) => `<button data-r="${i}">${r[0]}</button>`).join(''));
const slide = () => { const b = routesBox.children[route + 1]; Object.assign(routesBox.firstElementChild.style, {transform: `translate(${b.offsetLeft}px,${b.offsetTop}px)`, width: b.offsetWidth + 'px', height: b.offsetHeight + 'px'}); };
let step = 0, into = 0, rest = 0;
function choose(i) {
  route = i; step = into = rest = 0; slide(); const on = ROUTES[i][1], used = new Set(on.flatMap(e => EDGES[e].slice(0, 2)));
  [...routesBox.querySelectorAll('button')].forEach((b, n) => b.ariaPressed = n === i);
  for (const id in edge) { const yes = on.includes(id); edge[id].l.classList.toggle('on', yes); edge[id].tip.classList.toggle('tip', yes); if (yes) edge[id].l.parentNode.append(edge[id].tip); }
  for (const id in node) { node[id].classList.toggle('off', !used.has(id)); node[id].classList.remove('now'); }
  $('#route').textContent = ROUTES[i][2]; node[EDGES[on[0]][0]].classList.add('now'); lines.append(packet); placePacket();
}
function placePacket() { const e = edge[ROUTES[route][1][step]], q = e.l.getPointAtLength(e.len * ease(clamp(into))); packet.setAttribute('transform', `translate(${q.x},${q.y})`); packet.style.opacity = rest > 0 ? 0 : 1; }
routesBox.onclick = e => { const b = e.target.closest('button'); if (b) choose(+b.dataset.r); };
let mapOn = false, before = 0;
function travel(ts) {
  if (!mapOn) return;
  const dt = Math.min(.1, (ts - before) / 1000); before = ts;
  if (rest > 0) rest -= dt;
  else {
    const e = edge[ROUTES[route][1][step]]; into += dt / Math.min(2.2, Math.max(.6, e.len / 300));
    if (into >= 1) {
      const on = ROUTES[route][1], to = EDGES[on[step]][1]; for (const id in node) node[id].classList.toggle('now', id === to);
      into = 0; step++; rest = .45; if (step === on.length) { step = 0; rest = 1.5; }
    }
  }
  placePacket(); requestAnimationFrame(travel);
}
layout(); choose(0); new ResizeObserver(layout).observe(map); document.fonts?.ready.then(layout);
if (!calm) { const watchMap = new IntersectionObserver(([e]) => { const was = mapOn; mapOn = e.isIntersecting; if (mapOn && !was) requestAnimationFrame(ts => { before = ts; travel(ts); }); }); watchMap.observe(map); }

/* ---- the app ---- */
const TABS = [['History', 'Every move is listed, with its old and new name. One click takes it back.'], ['Rules', 'Write what you want the way you would say it. Drag rules to change which one wins.'], ['Review', 'The few files without a clue wait here. Pick a folder and they are filed.'], ['Dashboard', 'See how much was filed this week, and where it went.']];
$('#tabs').innerHTML = TABS.map((t, i) => `<button aria-pressed="${!i}" data-t="${i}"><b>${t[0]}</b><span><span><em>${t[1]}</em></span></span></button>`).join('');
$('#tabs').onclick = e => {
  const b = e.target.closest('button'); if (!b) return; $$('#tabs button').forEach(x => x.ariaPressed = x === b);
  const n = TABS[b.dataset.t][0], shot = $('#shot'); shot.src = `img/${n.toLowerCase()}.webp`; shot.alt = `The ${n} page of SortSense`;
  if (!calm) shot.animate([{opacity: .3, transform: 'translateX(18px)'}, {opacity: 1, transform: 'none'}], {duration: 420, easing: 'cubic-bezier(.2,.8,.2,1)'});
};
$('#copy').onclick = async e => { const b = e.currentTarget; try { await navigator.clipboard.writeText('sudo apt install ./SortSense.deb'); b.textContent = 'Copied'; } catch { getSelection().selectAllChildren($('.cmd code')); b.textContent = 'Selected'; } setTimeout(() => b.textContent = 'Copy', 1600); };
window.filmAt = t => { wanted = false; run(); now = t; frame(t); };
}
