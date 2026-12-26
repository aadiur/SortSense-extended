/* The SortSense screens. Data comes from the local API (app/service_api.py); nothing is loaded from elsewhere. */
{
const $ = (q, r = document) => r.querySelector(q), $$ = (q, r = document) => [...r.querySelectorAll(q)];
const esc = s => String(s ?? '').replace(/[&<>"']/g, c => `&#${c.charCodeAt()};`);
const calm = matchMedia('(prefers-reduced-motion:reduce)').matches, wait = ms => new Promise(r => setTimeout(r, calm ? 0 : ms));
const clamp = (v, a, b) => Math.max(a, Math.min(b, v)), spring = getComputedStyle(document.documentElement).getPropertyValue('--spring');
const ico = d => `<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.4" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="${d}"/></svg>`;
const ARROW = ico('M5 12h14M13 6l6 6-6 6'), X = ico('M5 5l14 14M19 5L5 19');
const FOLDER = '<svg viewBox="0 0 880 950" aria-hidden="true"><use href="#folder" width="880" height="950"/></svg>';
const GRIP = `<svg viewBox="0 0 16 24" fill="currentColor" aria-hidden="true">${[5, 12, 19].map(y => `<circle cx="4" cy="${y}" r="2"/><circle cx="12" cy="${y}" r="2"/>`).join('')}</svg>`;
const plural = (n, w) => `${n} ${w}${n === 1 ? '' : 's'}`, pct = v => Math.round(v * 100);
const base = p => String(p).split(/[\\/]/).filter(Boolean).pop() || p, parent = p => String(p).replace(/[\\/][^\\/]*$/, '');
const kind = n => (n.includes('.') ? n.split('.').pop() : 'file').slice(0, 3).toUpperCase();
const capital = s => s && s[0].toUpperCase() + s.slice(1);

/* ---- server ---- */
async function api(method, path, body) {
  const r = await fetch('/' + path, {method, headers: body ? {'Content-Type': 'application/json'} : {}, body: body && JSON.stringify(body)});
  if (r.status === 204) return null;
  const data = await r.json().catch(() => ({}));
  if (r.ok) return data;
  throw new Error(typeof data.detail === 'string' ? data.detail : data.detail?.[0]?.msg || 'That did not work. Please try again.');
}
const get = p => api('GET', p), post = (p, b) => api('POST', p, b);
const attempt = async f => { try { return await f(); } catch (e) { toast(e.message); return undefined; } };

const D = {}, S = {page: 'Dashboard', filter: 'All', find: '', shown: 100, drafts: {}, held: false, stale: false};
let known = null;   // operations already shown, to notice the ones SortSense adds by itself
async function load() {
  const [status, overview, review, rules, history, settings, folders] = await Promise.all(
    ['status', 'overview', 'review', 'rules', 'history?limit=5000', 'settings', 'folders'].map(get));
  Object.assign(D, {status, overview, review, rules, history, settings, folders});
}
async function refresh(enter) { S.stale = false; await load(); remember(); draw(enter); }
function remember(tell) {
  const fresh = known ? D.history.filter(h => !known.has(h.operation_id) && h.status === 'success' && h.by_user === false) : [];
  known = new Set(D.history.map(h => h.operation_id));
  if (tell && fresh.length === 1) toast(`${base(fresh[0].destination_path)} filed in ${fresh[0].folder}`, 'Undo', () => undo(fresh));
  else if (tell && fresh.length) toast(`${plural(fresh.length, 'file')} sorted`, 'Undo', () => undo(fresh));
  return fresh;
}
/* New files show up by themselves, but never under the user's hands */
const inUse = () => S.held || sorting || sheet.open || $('#main').contains(document.activeElement) && /^(INPUT)$/.test(document.activeElement.tagName);
let lost = false;
async function poll() {
  try {
    const s = await get('status');
    lost = false;
    if (s.revision !== D.status?.revision || s.busy !== D.status?.busy) S.stale = true;
    if (S.stale && !inUse()) { S.stale = false; await load(); remember(true); draw(); }
  } catch { if (!lost) { lost = true; toast('SortSense is not answering. Close it and open it again.'); } }
  setTimeout(poll, 1500);
}
async function undo(list) {
  let done = 0, why;
  for (const h of list) try { await post(`history/${h.operation_id}/undo`); done++; } catch (e) { why = e.message; }
  toast(why ? `Could not undo: ${why}` : done === 1 ? `${base(list[0].original_path)} is back in ${base(parent(list[0].original_path))}` : `${plural(done, 'file')} put back`);
  await refresh();
}

/* ---- toasts pile up; hover to spread them ---- */
const tray = $('#toasts');
function toast(text, label, act) {
  const t = document.createElement('div');
  t.className = 'toast new';
  t.innerHTML = `<span>${esc(text)}</span>${label ? `<button>${esc(label)}</button>` : ''}`;
  tray.prepend(t);
  const order = () => $$('.toast:not(.bye)', tray).forEach((e, i) => { e.style.setProperty('--n', i); e.inert = i > 2; });
  const bye = () => { t.classList.add('new', 'bye'); order(); setTimeout(() => t.remove(), 400); };
  t.offsetWidth; t.classList.remove('new'); order();
  if (label) $('button', t).onclick = () => { bye(); act(); };
  const tick = () => tray.matches(':hover,:focus-within') ? setTimeout(tick, 1500) : bye();
  setTimeout(tick, label ? 7000 : 5000);
}

/* ---- gliding tab: like a drop, it reaches the new place before it lets go of the old one ---- */
const places = {};
function glide(box, still) {
  const on = $('[aria-current],[aria-pressed=true]', box), g = $('.glide', box), key = box.id || S.page;
  if (!on || !g) return;
  const to = {x: on.offsetLeft, y: on.offsetTop, w: on.offsetWidth, h: on.offsetHeight}, was = places[key];
  if (was && !still && was.x === to.x && was.y === to.y && was.w === to.w) return put(g, to);
  places[key] = to; put(g, to); g.getAnimations().forEach(a => a.cancel());
  if (!was || still || calm) return;
  const x = Math.min(was.x, to.x), y = Math.min(was.y, to.y), across = was.y === to.y, mid = {x, y, w: Math.max(was.x + was.w, to.x + to.w) - x, h: Math.max(was.y + was.h, to.y + to.h) - y};
  const thin = across ? {...mid, y: y + 5, h: mid.h - 10} : {...mid, x: x + 12, w: mid.w - 24}, over = across ? {...to, y: to.y - 2, h: to.h + 4, x: to.x + 3, w: to.w - 6} : {...to, x: to.x - 4, w: to.w + 8, y: to.y + 3, h: to.h - 6};
  g.animate([{...box4(was), easing: 'cubic-bezier(.5,0,.6,1)'}, {...box4(thin), offset: .34, easing: 'cubic-bezier(.2,.7,.3,1)'}, {...box4(over), offset: .7, easing: 'ease-out'}, box4(to)], 560);
}
const box4 = b => ({transform: `translate(${b.x}px,${b.y}px)`, width: b.w + 'px', height: b.h + 'px'});
const put = (g, b) => Object.assign(g.style, box4(b));
const NAV = ['Dashboard', 'Review', 'Rules', 'History', 'Preferences'], nav = $('#nav');
nav.insertAdjacentHTML('beforeend', NAV.map(n => `<button data-go="${n}">${n}</button>`).join(''));
async function go(page) {
  $('#main').style.setProperty('--from', NAV.indexOf(page) < NAV.indexOf(S.page) ? -1 : 1);
  S.page = page; $('#main').scrollTop = 0;
  const i = NAV.indexOf(page); flow.i = i; ripple();
  draw(true); $('#main').focus({preventScroll: true});
}
nav.onclick = e => { const b = e.target.closest('button'); if (b) go(b.dataset.go); };

/* ---- the light behind the glass follows the page and leans towards the pointer; it rests when you do ---- */
const flow = {i: 0, x: 0, y: 0, at: [], raf: 0};
const goal = k => [[0, -46, -20, -60, -34][flow.i] * (k % 2 ? -.7 : 1) + flow.x * [16, -11, 8][k], [0, 26, 48, 12, 38][flow.i] * (k === 1 ? -1 : 1) + flow.y * [13, 9, -12][k]];
function ripple() {
  if (flow.raf) return;
  const step = () => {
    let moving = false;
    $$('#flow i').forEach((b, k) => { const g = goal(k), a = flow.at[k] ??= calm ? g : [0, 0], pull = calm ? 1 : [.05, .035, .06][k]; for (const d of [0, 1]) { a[d] += (g[d] - a[d]) * pull; if (Math.abs(g[d] - a[d]) > .05) moving = true; } b.style.transform = `translate(${a[0].toFixed(2)}%,${a[1].toFixed(2)}%)`; });
    flow.raf = moving ? requestAnimationFrame(step) : 0;
  };
  flow.raf = requestAnimationFrame(step);
}
let lit = null;
addEventListener('pointermove', e => {
  if (calm || e.pointerType === 'touch') return;
  flow.x = e.clientX / innerWidth - .5; flow.y = e.clientY / innerHeight - .5; ripple();
  const c = e.target.closest?.('.panel,.hero,.band,.trick');
  if (lit && lit !== c) lit.style.setProperty('--lit', 0);
  lit = c;
  if (c) { const b = c.getBoundingClientRect(); c.style.setProperty('--mx', e.clientX - b.left + 'px'); c.style.setProperty('--my', e.clientY - b.top + 'px'); c.style.setProperty('--lit', 55); }
}, {passive: true});
/* a number runs to its new value; a row that leaves closes the gap behind it */
const counted = {};
function count(e) {
  const key = e.dataset.n, to = +e.textContent, from = counted[key] ?? 0; counted[key] = to;
  if (calm || from === to) return;
  const t0 = performance.now(), step = t => { const k = Math.min(1, (t - t0) / 700); e.textContent = Math.round(from + (to - from) * (1 - (1 - k) ** 3)); if (k < 1) requestAnimationFrame(step); };
  step(t0);
}
async function leave(e) {
  if (!e || calm) return;
  e.classList.add('leave');
  await e.animate([{height: e.offsetHeight + 'px', opacity: 1, transform: 'none'}, {opacity: 0, transform: 'translateX(36px) scale(.96)', height: e.offsetHeight + 'px', offset: .45}, {height: 0, minHeight: 0, paddingBlock: 0, opacity: 0, transform: 'translateX(36px) scale(.96)'}], {duration: 460, easing: 'cubic-bezier(.4,0,.2,1)', fill: 'forwards'}).finished;
}

/* ---- see-through page, opening from where you clicked ---- */
const sheet = $('#sheet');
let px = innerWidth / 2, py = innerHeight / 2;
addEventListener('pointerdown', e => { px = e.clientX; py = e.clientY; }, true);
function open(title, html) {
  sheet.innerHTML = `<div class="head"><h2>${esc(title)}</h2><button class="x" aria-label="Close">${X}</button></div>${html}`;
  sheet.style.setProperty('--dx', (px - innerWidth / 2) * .7 + 'px'); sheet.style.setProperty('--dy', (py - innerHeight / 2) * .7 + 'px');
  if (!sheet.open) sheet.showModal();
  $('.x', sheet).onclick = () => sheet.close();
}
sheet.addEventListener('click', e => { if (e.target === sheet) sheet.close(); });
const time = t => new Date(t).toLocaleTimeString([], {hour: '2-digit', minute: '2-digit'});
const day = t => { const d = new Date(t), n = new Date(), y = new Date(); y.setDate(n.getDate() - 1); return d.toDateString() === n.toDateString() ? 'Today' : d.toDateString() === y.toDateString() ? 'Yesterday' : d.toLocaleDateString('en-GB', {weekday: 'long', day: 'numeric', month: 'long', year: d.getFullYear() === n.getFullYear() ? undefined : 'numeric'}); };
/* The engine's own words, made friendlier */
const say = s => String(s || '').replace(/^No subject or document-type evidence found in the extracted text$/, 'Nothing in the text says what it is about')
  .replace(/^No usable text extracted.*$/, 'It has too little text to go by').replace(/^Validation: /, '');
const now = h => h.status === 'undone' ? `now back in ${base(parent(h.destination_path))}` : h.status === 'failed' ? 'could not be moved' : `now in ${h.folder}`;
function openMove(h) {
  open(h.status === 'failed' ? 'This file was not moved' : 'What happened', `<div class="change"><s>${esc(base(h.original_path))}</s><b>${esc(base(h.destination_path))}</b></div>
<dl><dt>${h.status === 'failed' ? 'Should go to' : 'Now in'}</dt><dd>${esc(parent(h.destination_path))}</dd><dt>When</dt><dd>${day(h.timestamp)}, ${time(h.timestamp)}</dd>${h.rule_name ? `<dt>Rule</dt><dd>${esc(h.rule_name)}</dd>` : ''}${h.reason ? `<dt>Why</dt><dd>${h.reason.split('; ').map(say).map(esc).join('<br>')}</dd>` : ''}${h.confidence != null ? `<dt>How sure</dt><dd>${pct(h.confidence)}%</dd>` : ''}${h.status === 'failed' && h.error_message ? `<dt>Problem</dt><dd class="warn">${esc(h.error_message)}</dd>` : ''}</dl>
<div class="acts">${h.can_undo ? '<button class="btn go" id="undo"><span>Undo this move</span></button>' : ''}${D.app.can_browse && h.status !== 'failed' ? '<button class="btn" id="show">Open folder</button>' : ''}</div>`);
  if ($('#undo')) $('#undo').onclick = () => { sheet.close(); undo([h]); };
  if ($('#show')) $('#show').onclick = () => attempt(() => post('app/open-folder', {operation_id: h.operation_id}));
}
const byId = id => D.history.find(h => h.operation_id === id);
const row = (h, tail) => `<div class="item"><button class="txt" data-move="${esc(h.operation_id)}"><b>${esc(base(h.destination_path))}</b><br><small>was ${esc(base(h.original_path))}, ${esc(now(h))}</small></button><div class="r"><small>${time(h.timestamp)}</small>${tail || ''}</div></div>`;
const bindMoves = r => $$('[data-move]', r).forEach(b => b.onclick = () => openMove(byId(b.dataset.move)));
function openList(title, list, empty) {
  open(title, list.slice(0, 50).map(h => row(h)).join('') + (list.length > 50 ? '<p class="soft" style="margin-top:14px">Older ones are in History.</p>' : '') || `<p class="soft">${empty}</p>`);
  bindMoves(sheet);
}
async function openPlan() {
  open('If SortSense sorted your files now', '<p class="soft loading">Reading the files…</p>');
  const plan = await attempt(() => post('preview'));
  if (!plan) return sheet.close();
  if (!sheet.open) return;
  const n = plan.files.length, more = plan.untouched - n;
  open('If SortSense sorted your files now', `<p class="soft">${n ? 'Nothing has moved yet.' : 'There is nothing new to sort.'}</p>${plan.files.map(p => `<div class="item"><div><b>${esc(p.proposed_name)}</b><br><small>${esc(p.original_name)}, ${p.needs_review ? `would ask you${p.folder ? ` about ${esc(p.folder)}` : ''}` : `to ${esc(p.folder)}`}</small></div></div>`).join('')}${n && more > 0 ? `<p class="soft" style="margin-top:14px">${plural(more, 'other file')} not shown, or left alone because SortSense cannot read them.</p>` : ''}${n ? '<button class="btn go" style="margin-top:16px" id="planSort"><i></i><span>Sort these files</span></button>' : ''}`);
  if (n) $('#planSort').onclick = e => sortAll(e.currentTarget).then(() => sheet.close());
}
/* A folder from the system's dialog, or typed when the screens run in a browser */
async function chooseFolder(start) {
  if (D.app.can_browse) return (await attempt(() => post('app/choose-folder?start=' + encodeURIComponent(start || ''))))?.path;
  return new Promise(done => {
    open('Choose a folder', `<form><input class="in" id="typed" value="${esc(start || '')}" aria-label="Full folder path" autocomplete="off"><button class="btn go" style="margin-top:14px"><span>Use this folder</span></button></form>`);
    let path; $('form', sheet).onsubmit = e => { e.preventDefault(); path = $('#typed').value.trim(); sheet.close(); };
    sheet.addEventListener('close', () => done(path), {once: true}); $('#typed').focus();
  });
}

/* ---- button that becomes its own progress bar ---- */
let sorting = false;
async function sortAll(b) {
  if (sorting) return;
  sorting = true;
  const label = $('span', b), before = new Set(D.history.map(h => h.operation_id)), waiting = new Set(D.review.map(r => r.id));
  b.classList.add('busy');
  try {
    const {queued} = await post('organize-existing?only_untouched=true');
    for (let busy = queued; busy > 0;) {
      ({busy} = await get('status'));
      const done = clamp(queued - busy, 0, queued);
      b.style.setProperty('--p', Math.max(.06, done / queued)); label.textContent = busy ? `Sorting ${Math.min(done + 1, queued)} of ${queued}` : 'Done';
      await new Promise(r => setTimeout(r, busy ? 200 : 450));
    }
    await load(); remember();
    const moved = D.history.filter(h => !before.has(h.operation_id) && h.status === 'success'), ask = D.review.filter(r => !waiting.has(r.id)).length;
    toast([moved.length && `${plural(moved.length, 'file')} sorted`, ask && `${ask} ${ask === 1 ? 'needs' : 'need'} you`].filter(Boolean).join(', ') || 'Nothing here needed sorting', moved.length && 'Undo', () => undo(moved));
  } catch (e) { toast(e.message); }
  sorting = false; draw();
}

/* ---- pages ---- */
const shades = ['var(--s1)', 'var(--s2)', 'var(--s3)', 'var(--s4)', 'var(--s5)'];
const watched = () => D.settings.watch_dirs.map(base).join(', ');
const TYPES = {year: 'by year', month: 'by month', subject: 'by subject', semester: 'by semester', academic_year: 'by academic year', document_type: 'by type'};
function describe(r) {
  const c = r.conditions, what = [...c.document_types, ...c.subjects, ...c.keywords, ...c.extensions.map(e => '.' + e), c.academic_year, c.semester].filter(Boolean);
  const to = [r.destination.root && base(r.destination.root), ...r.destination.group_by.map(g => g[0] === '=' ? g.slice(1) : TYPES[g] || 'by ' + g.replace(/_/g, ' '))].filter(Boolean).join(', ');
  return `${what.length ? capital(what.join(', ').replace(/_/g, ' ')) : 'Every file'}${to ? `, to ${to}` : ''}${r.keep_original_name ? ', keeping the name' : ''}`;
}
const pages = {
  Dashboard() {
    const o = D.overview, w = D.review.length, all = o.automatic + o.by_user, share = all ? o.automatic / all : 0, C = 2 * Math.PI * 52;
    return `<div class="dash">
<section><h1>Dashboard</h1><div class="stats"><button data-open="filed"><span>Filed this week</span><div class="num" data-n="filed">${o.filed}</div></button><button data-go="Review"><span>Need you</span><div class="num" data-n="need">${w}</div></button><button data-open="undone"><span>Undone</span><div class="num" data-n="undone">${o.undone}</div></button></div></section>
<section class="hero"><div><h2>Sorted without asking you</h2><small>${o.untouched ? `${plural(o.untouched, 'older file')} in ${esc(watched())}` : 'Nothing new to sort'}</small><br><button class="btn go" id="sort" ${o.untouched ? '' : 'disabled'}><i></i><span>${o.untouched ? 'Sort them now' : 'All sorted'}</span></button></div>
<svg class="ring" viewBox="0 0 140 140" role="img" aria-label="${all ? `${pct(share)}% sorted without asking` : 'No files sorted this week'}"><circle cx="70" cy="70" r="63" fill="none" stroke="var(--soft)" stroke-width="5" stroke-dasharray="1 5.6" opacity=".55"/><circle cx="70" cy="70" r="52" fill="none" stroke="var(--line)" stroke-width="13"/>${share ? `<circle class="arc" cx="70" cy="70" r="52" fill="none" stroke="var(--acc)" stroke-width="13" stroke-linecap="round" stroke-dasharray="${C}" stroke-dashoffset="${C * (1 - share)}" transform="rotate(-90 70 70)"/>` : ''}<text x="70" y="79">${all ? pct(share) + '%' : '–'}</text></svg></section>
<section><div class="head"><h2>Activity</h2><small>Files a day, last 7 days</small></div><div style="position:relative"><svg id="chart" role="img" aria-label="Files sorted each day: ${o.days.map(d => d.count).join(', ')}"></svg><div id="tip"></div></div></section>
<section><div class="head"><h2>Where they went</h2></div>${o.folders.length ? `<div class="split" aria-hidden="true">${o.folders.slice(0, 5).map((f, i) => `<i style="flex-grow:${f.count};background-color:${shades[i]};box-shadow:inset 0 0 0 1px var(--line)"></i>`).join('')}</div><div class="rows">${o.folders.slice(0, 4).map((f, i) => `<button data-folder="${esc(f.path)}"><i style="background:${shades[i]}"></i><b>${esc(f.name)}</b><span>${pct(f.count / o.filed)}%</span></button>`).join('')}</div>` : `<p class="soft empty">Save a file to ${esc(watched())} and its folder will show up here.</p>`}</section>
<section class="band"><div><h2>Need you</h2><small>${w ? 'SortSense was not sure enough to move these.' : 'Nothing is waiting.'}</small></div>${D.review.slice(0, 3).map(r => `<button class="file" data-rev="${r.id}" title="${esc(r.original_name)}"><span class="kind">${esc(kind(r.original_name))}</span><b>${esc(r.original_name)}</b><small>${r.folder ? esc(r.folder) + '?' : 'No folder yet'}</small><small>${pct(r.confidence)}% sure</small></button>`).join('')}${w ? `<button class="file all" data-go="Review">Check ${w > 1 ? 'all ' + w : 'it'}${ARROW}</button>` : ''}</section></div>`;
  },
  Review() {
    const r = D.review[0];
    if (!r) return `<h1>Review</h1><div class="done" style="--i:1;height:70%">${FOLDER}<h2>Nothing to check</h2><small>Files SortSense is unsure about wait here for you.</small></div>`;
    const why = [...r.evidence, ...r.warnings.filter(w => !/^(Confidence |Not confident enough)/.test(w))].map(say).filter(Boolean);
    return `<div class="top"><div><h1>Review</h1><p class="soft">Drag a card right to file it, or left to leave the file where it is.</p></div></div><div class="deckwrap" style="--i:1"><div id="deck">${D.review.slice(0, 3).map(card).reverse().join('')}</div>
<div><h2>What SortSense saw</h2><p style="margin:10px 0 26px;overflow-wrap:anywhere">${why.map(esc).join('<br>') || 'Nothing it could use.'}</p>${r.error ? `<p class="warn" style="margin-bottom:26px" role="alert">Not moved: ${esc(r.error)}</p>` : ''}<h2>How sure it is</h2><div class="meter"><i style="width:${pct(r.confidence)}%"></i><u style="left:${pct(D.settings.confidence_threshold)}%"></u></div><small>${pct(r.confidence)}% sure. ${D.settings.auto_organize ? `It files on its own from ${pct(D.settings.confidence_threshold)}%.` : 'Filing on its own is off, so every file waits here.'}</small>${D.review.length > 1 ? `<h2 style="margin:30px 0 6px">Next</h2><ul>${D.review.slice(1, 6).map(n => `<li style="padding:7px 0;overflow-wrap:anywhere">${esc(n.original_name)}</li>`).join('')}</ul>${D.review.length > 6 ? `<small>and ${D.review.length - 6} more</small>` : ''}` : ''}</div></div>`;
  },
  Rules() {
    return `<div class="top"><div><h1>Rules</h1><p class="soft">Say what you want in your own words. If two rules fit one file, SortSense asks you. Drag them into order and the higher one wins.</p></div><button class="btn" id="plan">Preview on my files</button></div>
<form class="add" style="--i:1"><input class="in" id="rule" placeholder="Put electricity bills in Utilities by year" aria-label="New rule" autocomplete="off" maxlength="2000"><button class="btn go"><span>Add rule</span></button></form><p class="note" id="note" role="status"></p>
<ol class="panel" id="rules" style="--i:2">${D.rules.map(r => `<li class="item ${r.enabled ? '' : 'off'}" data-id="${esc(r.id)}"><button class="grip" data-k="grip-${esc(r.id)}" aria-label="Move ${esc(r.rule_name)}. Use the arrow keys.">${GRIP}</button><div><b>${esc(r.raw_instruction || r.rule_name)}</b><br><small>${esc(describe(r))}</small></div><div class="r">${r.enabled ? '' : '<button class="btn" data-on>Turn on</button>'}<button class="btn del" aria-label="Delete ${esc(r.rule_name)}"><i></i><span>Delete</span></button></div></li>`).join('') || '<li class="empty">No rules yet. SortSense goes by your folders and what each file says.</li>'}</ol>`;
  },
  History() {
    return `<div class="top"><div><h1>History</h1><p class="soft">Every move can be taken back.</p></div><div class="tools"><input class="in find" id="find" type="search" placeholder="Find a file" aria-label="Find a file" value="${esc(S.find)}" autocomplete="off"><div class="seg"><i class="glide"></i>${['All', 'Filed', 'Undone'].map(f => `<button data-f="${f}" aria-pressed="${f === S.filter}">${f}</button>`).join('')}</div></div></div><div id="log" style="--i:1">${log()}</div>`;
  },
  Preferences() {
    const s = D.settings, o = (k, t, d) => `<div class="item"><div><b>${t}</b><br><small>${d}</small></div><button class="sw" role="switch" data-opt="${k}" aria-checked="${s[k]}" aria-label="${t}"></button></div>`, env = Object.keys(s.set_by_environment).length;
    return `<div class="top"><div><h1>Preferences</h1><p class="soft">Changes are saved as you make them.${env ? ' Some are set by this computer\'s environment and return at the next start.' : ''}</p></div></div><div class="set" style="--i:1"><div style="display:grid;gap:22px"><section class="panel"><h2>Sorting</h2>${o('auto_organize', 'File on its own', 'When off, every file waits for you.')}${o('ocr', 'Read scans and photos', 'Finds the text inside pictures.')}<label><span>Ask me below <b id="lim">${pct(s.confidence_threshold)}%</b> sure</span><input type="range" id="limit" min="50" max="99" value="${pct(s.confidence_threshold)}"></label></section>
<section class="panel" id="updates">${updates()}</section></div>
<div style="display:grid;gap:22px"><section class="panel"><h2>Watched folders</h2>${s.watch_dirs.map(d => `<div class="folder"><span>${esc(d)}</span>${s.watch_dirs.length > 1 ? `<button class="x" data-drop="${esc(d)}" aria-label="Stop watching ${esc(d)}">${X}</button>` : ''}</div>`).join('')}<button class="btn" id="addWatch">Add a folder</button></section>
<section class="panel"><h2>Local AI</h2>${o('enable_ai', 'Ask a local AI when unsure', 'Optional. SortSense works fully without it.')}${s.enable_ai ? `<p id="ai" class="soft" role="status">Checking…</p><form id="aiForm"><label>Model<input class="in" id="model" value="${esc(s.gemma_model)}" autocomplete="off"></label><label>Ollama address<input class="in" id="host" value="${esc(s.ollama_host)}" autocomplete="off"></label><button class="btn">Save</button></form>` : ''}</section></div></div>`;
  }};
function log() {
  const q = S.find.trim().toLowerCase(), l = D.history.filter(h => (S.filter === 'All' || (S.filter === 'Undone' ? h.status === 'undone' : h.status === 'success')) && (!q || [h.original_path, h.destination_path, h.rule_name].some(t => String(t || '').toLowerCase().includes(q))));
  let last = '', html = '';
  for (const h of l.slice(0, S.shown)) {
    const d = day(h.timestamp);
    if (d !== last) { html += `${last ? '</div>' : ''}<h2 class="day">${d}</h2><div class="panel">`; last = d; }
    html += row(h, h.can_undo ? `<button class="btn" data-undo="${esc(h.operation_id)}">Undo</button>` : `<small>${h.status === 'undone' ? 'Undone' : 'Not moved'}</small>`);
  }
  return html ? html + '</div>' + (l.length > S.shown ? '<button class="btn" id="more" style="margin-top:18px">Show older</button>' : '') : `<div class="panel"><p class="empty">${q ? 'No file matches.' : 'Nothing here yet.'}</p></div>`;
}
const draft = c => S.drafts[c.id] ??= {name: c.proposed_name, path: c.destination, folder: c.folder};
function card(c, i) {
  const d = draft(c), picks = [...new Map([[d.path, d.folder], [c.destination, c.folder], ...D.folders.map(f => [f.path, f.name])].filter(f => f[0])).entries()].slice(0, 7);
  return `<article class="sheetcard" data-i="${i}" ${i ? 'inert' : ''} style="transform:translateY(${i * 16}px) scale(${1 - i * .045});z-index:${3 - i}"><div><small>${esc(c.original_name)}</small></div><label>Name<input class="in" id="name-${c.id}" value="${esc(d.name)}" autocomplete="off" spellcheck="false"></label><div><p style="font-weight:500;margin-bottom:8px">Folder</p><div class="chips">${picks.map(([p, n]) => `<button data-pick="${esc(p)}" data-name="${esc(n)}" title="${esc(p)}" aria-pressed="${p === d.path}">${esc(n)}</button>`).join('')}<button data-other>Other…</button></div><small class="path">${d.path ? esc(d.path) : 'Pick where this file belongs.'}</small></div><div class="acts"><button class="btn" data-act="leave">Leave it there</button><button class="btn go" data-act="file"><span>File it</span></button></div></article>`;
}

function draw(enter) {
  const m = $('#main'), a = document.activeElement, keep = m.contains(a) && (a.id ? '#' + CSS.escape(a.id) : a.dataset.k && `[data-k="${CSS.escape(a.dataset.k)}"]`);
  m.innerHTML = pages[S.page]();
  if (!enter) $$('main>*').forEach(e => e.style.animation = 'none');
  if (keep) $(keep)?.focus({preventScroll: true});
  $$('button', nav).forEach(b => { b.toggleAttribute('aria-current', b.dataset.go === S.page); b.innerHTML = b.dataset.go + (b.dataset.go === 'Review' && D.review.length ? ` <b>${D.review.length}</b>` : ''); });
  glide(nav);
  $('#watching').setAttribute('aria-checked', D.status.running); $('#watchtext').textContent = D.status.running ? `Watching ${watched()}` : 'Paused';
  $$('[data-go]', m).forEach(b => b.onclick = () => go(b.dataset.go)); bindMoves(m);
  ({Dashboard: dashboard, Review: review, Rules: rules, History: history_, Preferences: prefs})[S.page](m);
}

function dashboard() {
  $('#sort').onclick = e => sortAll(e.currentTarget);
  $('[data-open=filed]').onclick = () => openList('Latest files', D.history.filter(h => h.status === 'success'), 'Files that SortSense moves will be listed here.');
  $('[data-open=undone]').onclick = () => openList('Undone moves', D.history.filter(h => h.status === 'undone'), 'When you undo a move, SortSense leaves that file alone. It will be listed here.');
  $$('[data-folder]').forEach(b => b.onclick = () => openList(base(b.dataset.folder), D.history.filter(h => h.status === 'success' && parent(h.destination_path) === b.dataset.folder)));
  $$('[data-rev]').forEach(b => b.onclick = () => { front = +b.dataset.rev; lead(); go('Review'); });
  $$('[data-n]').forEach(count); chart(); magnet($('#sort'));
}
let front = null;   // the card the user asked for stays on top until it is dealt with
function lead() { const i = D.review.findIndex(r => r.id === front); if (i > 0) D.review.unshift(...D.review.splice(i, 1)); }
let at = 6;
function chart() {
  const s = $('#chart'); if (!s) return;
  const days = D.overview.days, v = days.map(d => d.count), w = s.clientWidth, H = 172, max = Math.max(4, Math.ceil(Math.max(...v) / 4) * 4), L = 12 + String(max).length * 9;
  const x = i => L + 8 + i * (w - L - 22) / 6, y = n => 12 + (1 - n / max) * (H - 46), P = v.map((n, i) => [x(i), y(n)]);
  let d = `M${P[0]}`;
  for (let i = 0; i < 6; i++) { const k = (P[i + 1][0] - P[i][0]) / 2.3; d += `C${P[i][0] + k},${P[i][1]} ${P[i + 1][0] - k},${P[i + 1][1]} ${P[i + 1]}`; }
  const name = i => i === 6 ? 'Today' : new Date(days[i].date + 'T12:00').toLocaleDateString('en', {weekday: 'short'});
  s.innerHTML = [0, .5, 1].map(f => `<line x1="${L}" x2="${w}" y1="${y(max * f)}" y2="${y(max * f)}" stroke="var(--line)"/><text x="0" y="${y(max * f) + 5}">${max * f}</text>`).join('') + v.map((_, i) => `<text x="${x(i)}" y="${H - 3}" text-anchor="${i === 6 ? 'end' : 'middle'}" ${i === 6 ? 'dx="14"' : ''}>${name(i)}</text>`).join('') + `<path d="${d}" fill="none" stroke="var(--pill)" stroke-width="4" stroke-linecap="round"/><circle r="8" fill="var(--acc)" stroke="var(--card)" stroke-width="3" style="transition:transform .35s ${spring}"/>`;
  const point = i => { at = i; $('circle', s).style.transform = `translate(${P[i][0]}px,${P[i][1]}px)`; const t = $('#tip'); const high = P[i][1] < 88; t.style.left = high ? (i > 3 ? P[i][0] - 58 : P[i][0] + 58) + 'px' : clamp(P[i][0], 44, w - 44) + 'px'; t.style.top = (high ? Math.max(-14, P[i][1] - 44) : P[i][1] - 88) + 'px'; t.innerHTML = `<b>${v[i]}</b>${v[i] === 1 ? 'file' : 'files'}, ${name(i)}`; };
  point(at);
  s.onpointermove = s.onpointerdown = e => { const i = clamp(Math.round((e.clientX - s.getBoundingClientRect().left - L - 8) / ((w - L - 22) / 6)), 0, 6); if (i !== at) point(i); };
}
const ro = new ResizeObserver(() => { if (!D.status) return; glide(nav, true); $$('.seg').forEach(b => glide(b, true)); if (S.page === 'Dashboard') chart(); });
ro.observe($('#main'));

/* ---- review cards: they lean with the speed of your hand ---- */
function review(m) {
  const top = $('.sheetcard[data-i="0"]', m); if (!top) return;
  const c = D.review[0], d = draft(c), name = $('input', top);
  front = c.id;
  name.oninput = () => d.name = name.value;
  const pick = (path, folder) => { d.path = path; d.folder = folder; draw(); };
  $$('[data-pick]', top).forEach(b => b.onclick = () => pick(b.dataset.pick, b.dataset.name));
  $('[data-other]', top).onclick = async () => { S.held = true; const p = await chooseFolder(d.path || D.settings.sorted_base_dir); S.held = false; if (p) pick(p, base(p)); };
  const refuse = text => { top.style.transform = ''; top.classList.remove('shake'); top.offsetWidth; top.classList.add('shake'); toast(text); };
  const send = async (dir, v = 0) => {
    if (top.gone) return;
    if (dir > 0 && !d.path) return refuse('Pick a folder for this one first');
    if (dir > 0 && !d.name.trim()) return refuse('Give the file a name first');
    top.gone = S.held = true;
    let result;
    try { result = dir > 0 ? await post(`review/${c.id}/approve`, {name: d.name, destination: d.path}) : await post(`review/${c.id}/reject`); }
    catch (e) { top.gone = S.held = false; refuse(e.message); D.review = await get('review').catch(() => D.review); lead(); if (D.review[0]?.id !== c.id || D.review[0].error) draw(); return; }
    top.style.transition = 'transform .42s cubic-bezier(.4,0,.8,.6),opacity .42s'; top.style.transform = `translate(${dir * innerWidth * .6}px,${-20 - Math.abs(v) * 20}px) rotate(${dir * 18}deg)`; top.style.opacity = 0;
    $$('.sheetcard:not([data-i="0"])', m).forEach(e => { const i = e.dataset.i - 1; e.style.transform = `translateY(${i * 16}px) scale(${1 - i * .045})`; });
    await wait(330);
    delete S.drafts[c.id]; front = null; S.held = false;
    await attempt(() => refresh());
    if (dir > 0) toast(`Filed in ${result.folder}`, 'Undo', () => undo([byId(result.operation_id)]));
    else toast(`${c.original_name} stays where it is`, 'Undo', async () => { await attempt(() => post(`review/${c.id}/reopen`)); await refresh(); });
  };
  $$('[data-act]', top).forEach(b => b.onclick = () => send(b.dataset.act === 'file' ? 1 : -1));
  let sx, sy, lx, ly, lt, v = 0, tilt = 0, on = false, raf;
  const paint = () => { tilt += (clamp(v * 16, -16, 16) - tilt) * .18; v *= .9; top.style.transform = `translate(${lx - sx}px,${(ly - sy) * .25}px) rotate(${tilt + (lx - sx) * .012}deg)`; if (on) raf = requestAnimationFrame(paint); };
  top.onpointerdown = e => { if (e.button || top.gone || e.target.closest('button,input,label')) return; on = S.held = true; sx = lx = e.clientX; sy = ly = e.clientY; lt = e.timeStamp; v = 0; top.setPointerCapture(e.pointerId); top.classList.add('drag'); paint(); };
  top.onpointermove = e => { if (!on) return; const dt = Math.max(1, e.timeStamp - lt); v = v * .6 + (e.clientX - lx) / dt * .4; lx = e.clientX; ly = e.clientY; lt = e.timeStamp; };
  top.onpointerup = top.onpointercancel = e => { if (!on) return; on = S.held = false; cancelAnimationFrame(raf); top.classList.remove('drag'); const dx = lx - sx; if (e.type === 'pointerup' && (Math.abs(dx) > 130 || Math.abs(v) > .8 && Math.abs(dx) > 40)) send(Math.sign(dx), v); else top.style.transform = ''; };
}

/* ---- rules: drag to order; Delete becomes a progress bar ---- */
function rules() {
  const list = $('#rules');
  $('#plan').onclick = openPlan;
  $('.add').onsubmit = async e => {
    e.preventDefault();
    const box = $('#rule'), text = box.value.trim();
    if (!text) { $('#note').textContent = 'Write a rule first.'; return box.focus(); }
    try { const r = await post('rules', {instruction: text}); await refresh(); $('#rule').value = ''; $('#note').textContent = `Added: ${describe(r)}.`; }
    catch (err) { $('#note').textContent = err.message; }
    $('#rule').focus();
  };
  const reorder = async (r, to) => { const ids = D.rules.map(x => x.id), from = ids.indexOf(r.id); if (to < 0 || to >= ids.length || to === from) return draw(); ids.splice(to, 0, ...ids.splice(from, 1)); const done = await attempt(() => api('PUT', 'rules/order', {ids})); if (done) D.rules = done; await attempt(() => refresh()); };
  $$('.item[data-id]', list).forEach(li => {
    const r = D.rules.find(x => x.id === li.dataset.id);
    if (!r.enabled) $('[data-on]', li).onclick = async () => { await attempt(() => api('PATCH', 'rules/' + r.id, {enabled: true})); await refresh(); };   // rules switched off in an earlier version
    const b = $('.del', li), TIME = 1300; let timer = 0;
    const label = t => $('span', b).innerHTML = t;
    const keep = () => { clearTimeout(timer); timer = 0; S.held = false; b.classList.remove('busy'); label('Delete'); };
    b.onclick = () => {
      if (b.classList.contains('done')) return;
      if (timer) return keep();
      S.held = true; b.style.setProperty('--time', TIME + 'ms'); b.classList.add('busy'); label('Keep it');
      timer = setTimeout(async () => {
        b.disabled = true;   // too late to keep it
        const gone = await attempt(() => api('DELETE', 'rules/' + r.id));
        if (gone === undefined) { b.disabled = false; return keep(); }
        b.classList.remove('busy'); b.classList.add('done'); label(ico('M5 12.5l4.5 4.5L19 7.5'));
        await wait(420); await leave(li); S.held = false; await refresh();
        toast('Rule deleted', 'Undo', async () => { await attempt(() => post(`rules/${r.id}/restore`)); await refresh(); });
      }, TIME);
    };
    const g = $('.grip', li);
    g.onkeydown = e => { const step = {ArrowUp: -1, ArrowDown: 1}[e.key]; if (step) { e.preventDefault(); reorder(r, D.rules.indexOf(r) + step); } };
    g.onpointerdown = e => {
      if (e.button) return;
      e.preventDefault(); g.focus(); g.setPointerCapture(e.pointerId); S.held = true;
      const items = $$('.item', list), i = items.indexOf(li), H = li.offsetHeight, y0 = e.clientY; let j = i;
      li.classList.add('lift'); items.forEach(o => o.style.transition = o === li ? 'none' : 'transform .35s ' + spring);
      g.onpointermove = ev => { const dy = ev.clientY - y0; li.style.transform = `translateY(${dy}px) rotate(${clamp(ev.movementY * .25, -2, 2)}deg)`; j = clamp(i + Math.round(dy / H), 0, items.length - 1); items.forEach((o, k) => { if (o !== li) o.style.transform = `translateY(${k > i && k <= j ? -H : k < i && k >= j ? H : 0}px)`; }); };
      g.onpointerup = g.onpointercancel = () => { g.onpointermove = g.onpointerup = g.onpointercancel = null; li.style.transition = 'transform .3s ' + spring; li.style.transform = `translateY(${(j - i) * H}px)`; setTimeout(() => { S.held = false; reorder(r, j); }, calm ? 0 : 260); };
    };
  });
}
function history_(m) {
  const bind = () => { bindMoves(m); $$('[data-undo]', m).forEach(b => b.onclick = async () => { b.disabled = true; if (S.filter === 'Filed') await leave(b.closest('.item')); undo([byId(b.dataset.undo)]); }); if ($('#more')) $('#more').onclick = () => { S.shown += 200; again(); }; }, again = () => { $('#log').innerHTML = log(); bind(); };
  glide($('.seg')); bind();
  $('#find').oninput = e => { S.find = e.target.value; S.shown = 100; again(); };
  $$('[data-f]').forEach(b => b.onclick = () => { S.filter = b.dataset.f; S.shown = 100; draw(); });
}
const AI = {gemma_active: 'Ready. It helps when SortSense is unsure.', model_missing: 'Ollama is running, but this model is not installed. SortSense carries on without it.', ollama_unavailable: 'Ollama is not running. SortSense carries on without it.', request_failed: 'The last request failed. SortSense carries on without it.', not_included: 'This copy of SortSense was built without AI support. It carries on without it.'};
async function change(values, quiet) { const s = await attempt(() => api('PATCH', 'settings', values)); await attempt(() => refresh()); if (s && !quiet) toast('Saved'); return s; }
const bindOptions = r => $$('[data-opt]', r).forEach(b => b.onclick = async () => { const k = b.dataset.opt, on = b.getAttribute('aria-checked') !== 'true'; b.setAttribute('aria-checked', on); await wait(420); await change({[k]: on}, true); });
function prefs() {
  const s = D.settings;
  bindOptions($('#main'));
  $('#limit').oninput = e => $('#lim').textContent = e.target.value + '%';
  $('#limit').onchange = e => change({confidence_threshold: e.target.value / 100}, true);
  $$('[data-drop]').forEach(b => b.onclick = () => change({watch_dirs: s.watch_dirs.filter(d => d !== b.dataset.drop)}));
  $('#addWatch').onclick = async () => { const p = await chooseFolder(s.watch_dirs[0]); if (p) change({watch_dirs: [...s.watch_dirs, p]}); };
  bindUpdates(); lookForUpdate();
  if ($('#ai')) { get('ai').then(r => { if ($('#ai')) $('#ai').textContent = AI[r.state] || ''; }).catch(() => {}); $('#aiForm').onsubmit = e => { e.preventDefault(); change({gemma_model: $('#model').value, ollama_host: $('#host').value}); }; }
}

/* ---- new versions ---- */
let told = null;
function updates() {
  const u = D.update || {}, v = esc(u.version || ''), ready = u.state === 'ready';
  const text = !u.installed ? 'This copy runs from its source code. Get the newest with <b>git pull</b>.' : ready ? `Version ${v} is ready.${!u.needs_password && D.settings.auto_update ? ' It is installed when you close SortSense.' : ''}` : u.state === 'downloading' ? `Downloading version ${v}…` : u.state === 'checking' ? 'Looking for a new version…' : u.state === 'failed' ? 'Could not check right now. SortSense tries again later.' : u.checked_at ? 'You have the newest version.' : 'Not checked yet.';
  return `<h2>Version ${esc(D.app.version)}</h2>${u.installed ? `<div class="item"><div><b>Update by itself</b><br><small>Gets new versions from GitHub. Nothing about you or your files is sent.</small></div><button class="sw" role="switch" data-opt="auto_update" aria-checked="${D.settings.auto_update}" aria-label="Update by itself"></button></div>` : ''}<p class="soft" style="padding-top:12px" role="status">${text}</p>${!u.installed ? '' : ready ? `<button class="btn go" id="updateNow"><span>${u.needs_password ? 'Install and restart' : 'Restart now'}</span></button>` : '<button class="btn" id="updateCheck">Check now</button>'}`;
}
const updateNow = () => attempt(() => post('app/update/install'));
function bindUpdates() {
  if ($('#updateNow')) $('#updateNow').onclick = updateNow;
  if ($('#updateCheck')) $('#updateCheck').onclick = async () => { await attempt(() => post('app/update/check')); lookForUpdate(); };
}
let looking;
async function lookForUpdate() {
  clearTimeout(looking);
  const u = await get('app/update').catch(() => null), before = JSON.stringify(D.update);
  if (u) D.update = u;
  if (u && JSON.stringify(u) !== before && $('#updates') && !$('#updates').contains(document.activeElement?.closest('[data-opt]'))) { $('#updates').innerHTML = updates(); bindUpdates(); bindOptions($('#updates')); }
  if (u?.state === 'ready' && told !== u.version) { told = u.version; toast(`SortSense ${u.version} is ready`, u.needs_password ? 'Install' : 'Restart now', updateNow); }
  if (u?.installed) looking = setTimeout(lookForUpdate, /checking|downloading/.test(u.state) ? 1500 : 60000);
}

/* ---- dark and light: the new one spreads from the switch ---- */
const night = matchMedia('(prefers-color-scheme:dark)'), html = document.documentElement;
function theme(t) { html.dataset.theme = t === 'system' ? (night.matches ? 'dark' : 'light') : t; }
night.addEventListener('change', () => D.settings && theme(D.settings.theme));
$('#look').onclick = e => {
  const next = html.dataset.theme === 'dark' ? 'light' : 'dark', b = e.currentTarget.getBoundingClientRect(), x = b.left + b.width / 2, y = b.top + b.height / 2;
  D.settings.theme = next; attempt(() => api('PATCH', 'settings', {theme: next}));
  if (!document.startViewTransition || calm) return theme(next);
  const radius = Math.hypot(Math.max(x, innerWidth - x), Math.max(y, innerHeight - y)), place = `at ${x}px ${y}px`;
  document.startViewTransition(() => theme(next)).ready.then(() => html.animate({clipPath: [`circle(0 ${place})`, `circle(${radius}px ${place})`]}, {duration: 480, easing: 'cubic-bezier(.76,0,.24,1)', pseudoElement: '::view-transition-new(root)'}), () => {});
};
$('#watching').onclick = async e => { const b = e.currentTarget, on = b.getAttribute('aria-checked') !== 'true'; b.setAttribute('aria-checked', on); await attempt(() => post(on ? 'watch/start' : 'watch/stop')); await wait(300); await attempt(() => refresh()); };

/* ---- magnetic button ---- */
function magnet(b) {
  if (!b || calm || !matchMedia('(hover:hover)').matches) return;
  const z = b.parentElement; b.style.transition = 'translate .5s ' + spring + ',scale .3s';
  z.onpointermove = e => { const r = b.getBoundingClientRect(), dx = e.clientX - r.left - r.width / 2, dy = e.clientY - r.top - r.height / 2; b.style.translate = Math.hypot(dx, dy) < 130 ? `${dx * .18}px ${dy * .24}px` : '0 0'; };
  z.onpointerleave = () => b.style.translate = '0 0';
}

/* ---- opening: paper leaves the folder, its letters sort themselves, it becomes the first page ----
   The first time it leads to the welcome page; later it is quicker and leads straight to the app. */
const intro = $('#intro'), paper = $('#paper'), hello = $('#hello');
let run = 0, trickT, full = true;
async function play(whole) {
  const me = ++run, rate = whole ? 1 : 1.5, go = (e, k, o) => { const a = e.animate(k, {fill: 'both', ...o}); a.playbackRate = rate; return a; }, pause = ms => wait(ms / rate);
  full = whole; clearTimeout(trickT); intro.style.display = ''; hello.classList.remove('on'); $('#start').classList.remove('go2'); $('#skip').hidden = false; $('#win').inert = true;
  const f = $('#fold'); f.style.visibility = '';
  f.innerHTML = '<path id="trail" d="M490 455Q800 440 945 760" fill="none" stroke="url(#tg)" stroke-width="15" stroke-linecap="round" pathLength="1" stroke-dasharray="1" stroke-dashoffset="1" opacity="0"/>' + $('#folder').innerHTML;
  [intro, f, paper, ...$$('*', paper)].forEach(e => e.getAnimations().forEach(a => a.cancel()));
  $('#word').innerHTML = [...'SortSense'].map(c => `<span aria-hidden="true">${c}</span>`).join('');
  if (calm) return arrive();
  const pp = $('.pp', f);
  go(pp, [{transform: 'translate(70px,430px)'}, {transform: 'translate(70px,430px)'}], {duration: 1});
  go(f, [{opacity: 0, transform: 'translateY(60px) scale(.7)'}, {opacity: 1, transform: 'none'}], {duration: 800, easing: spring});
  await pause(620); if (me !== run) return;
  go($('#trail'), [{strokeDashoffset: 1, opacity: 1}, {strokeDashoffset: 0, opacity: 1}], {duration: 520, easing: 'ease-in'});
  await pause(330); if (me !== run) return;
  go(pp, [{transform: 'translate(70px,430px)'}, {transform: 'none'}], {duration: 800, easing: spring});
  await pause(780); if (me !== run) return;
  const a = pp.getBoundingClientRect(), s = a.width / 470, ox = a.left + a.width / 2 - innerWidth / 2, oy = a.top + a.height * .42 - innerHeight / 2;
  pp.style.opacity = 0;
  go(paper, [{opacity: 1, transform: `translate(${ox}px,${oy}px) rotate(-20deg) scale(${s})`}, {opacity: 1, transform: 'translate(0,-8px) rotate(3deg) scale(1.06)', offset: .72}, {opacity: 1, transform: 'none'}], {duration: 900, easing: 'cubic-bezier(.3,.7,.2,1)'});
  go(f, [{opacity: 1, transform: 'none'}, {opacity: 0, transform: 'translateY(46vh) scale(.8)'}], {duration: 800, easing: 'cubic-bezier(.5,0,.8,.4)'});
  await pause(560); if (me !== run) return;
  const L = $$('#word span'), off = []; let end = L[0].offsetLeft;
  [3, 6, 1, 8, 4, 0, 7, 2, 5].forEach(k => { off[k] = end - L[k].offsetLeft; end += L[k].offsetWidth; });
  L.forEach((e, i) => { const lean = `translate(${off[i]}px,${i % 2 ? 7 : -7}px) rotate(${(i % 2 ? 1 : -1) * (8 + i)}deg)`; go(e, [{opacity: 0, transform: `translate(${off[i]}px,-26px) rotate(${(i % 2 ? 1 : -1) * (10 + i * 3)}deg)`}, {opacity: 1, transform: lean, offset: .28, easing: 'ease-in-out'}, {opacity: 1, transform: lean, offset: .42, easing: spring}, {opacity: 1, transform: 'none'}], {duration: 1500, delay: i * 35}); });
  $$('#paper u').forEach((u, i) => go(u, [{transform: 'scaleX(0)'}, {transform: 'scaleX(1)'}], {duration: 500, delay: 950 + i * 120, easing: 'cubic-bezier(.2,.8,.2,1)'}));
  await pause(2150); if (me !== run) return;
  const big = Math.max(innerWidth / 300, innerHeight / 380);
  go(paper, [{opacity: 1, transform: 'none'}, {opacity: 1, transform: `scale(${big * .9})`, offset: .6}, {opacity: 0, transform: `scale(${big * 1.15})`}], {duration: 900, easing: 'cubic-bezier(.6,0,.3,1)'});
  go($('#word'), [{opacity: 1}, {opacity: 0}], {duration: 280});
  await pause(520); if (me === run) arrive();
}
function arrive() { ++run; $('#skip').hidden = true; if (full) welcome(); else enter(innerWidth / 2, innerHeight / 2, false); }
function welcome() { $('#fold').style.visibility = 'hidden'; if (calm) paper.style.opacity = 0; hello.classList.add('on'); trick(); $('#start').focus({preventScroll: true, focusVisible: false}); }
$('#skip').onclick = () => { [paper, ...$$('*', paper)].forEach(e => e.getAnimations().forEach(a => a.cancel())); arrive(); };
/* a messy name turning into a proper one */
let tn = 0;
function trick() {
  const [a, b, c] = [['scan_003.pdf', 'Electricity_Bill_September_2026.pdf', 'Bills'], ['final FINAL v2.docx', 'Data_Structures_Assignment_3.docx', 'College'], ['IMG_2231.jpg', 'Blood_Test_Report_July_2026.jpg', 'Health']][tn++ % 3], o = $('#trick'), t = $('#trickto'), abc = 'abcdefghijklmnopqrstuvwxyz_';
  o.textContent = a; t.textContent = 'Just downloaded'; let n = 0;
  const step = () => { n += calm ? 99 : 1; o.textContent = [...b].map((ch, i) => i < n ? ch : i < Math.max(a.length, n + 5) ? abc[(i * 7 + n * 3) % 27] : '').join(''); if (n < b.length) trickT = setTimeout(step, 28); else { t.textContent = 'Filed in ' + c; trickT = setTimeout(trick, 2600); } };
  trickT = setTimeout(step, 1500);
}
function enter(x, y, shrink = true) {
  clearTimeout(trickT); $('#win').inert = false; $('#fold').style.visibility = 'hidden'; go('Dashboard');
  const a = intro.animate(shrink ? [{clipPath: 'circle(150% at 50% 50%)'}, {clipPath: `circle(0% at ${x}px ${y}px)`}] : [{opacity: 1}, {opacity: 0}], {duration: calm ? 1 : shrink ? 850 : 420, easing: 'cubic-bezier(.7,0,.2,1)', fill: 'both'});
  a.onfinish = () => { intro.style.display = 'none'; a.cancel(); };
}
/* the arrow crosses the button first, then the app opens */
$('#start').onclick = async () => { const b = $('#start'); if (b.classList.contains('go2')) return; b.classList.add('go2'); b.style.translate = '0 0'; post('app/welcomed').catch(() => {}); await wait(780); const r = b.getBoundingClientRect(); enter(r.right - 34, r.top + 33); };
magnet($('#start')); $('#replay').onclick = () => play(true);

/* A file dropped on the window must not replace the app with its contents */
for (const t of ['dragover', 'drop']) addEventListener(t, e => e.preventDefault());
$('#main').onscroll = e => { if (e.target.scrollLeft) e.target.scrollLeft = 0; };   // a dragged card must not pull the page along
$('#main').tabIndex = -1; $('#main').style.outline = 'none';
(async () => {
  D.app = await get('app/state'); await load(); remember(); theme(D.settings.theme); await document.fonts.ready;
  draw(true); play(D.app.first_run); post('app/ready').catch(() => {}); setTimeout(poll, 1500); lookForUpdate();
})().catch(() => { intro.style.display = 'none'; $('#main').innerHTML = '<h1>SortSense could not start</h1><p style="margin-top:14px">Close this window and open it again. If this keeps happening, the reason is in the file sortsense.log in the .sortsense folder of your user folder.</p>'; });
}
