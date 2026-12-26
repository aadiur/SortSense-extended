/* The SortSense screens, desktop look (a preview at /next/, not part of the installers). Data comes from the local API (app/service_api.py); nothing is loaded from elsewhere. */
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

/* ---- navigation ---- */
const NAV = {Dashboard: 'M4 13h7V4H4zM13 20h7v-9h-7zM4 20h7v-4H4zM13 8h7V4h-7z', Review: 'M9 11l3 3 8-8M20 12v7a1 1 0 0 1-1 1H5a1 1 0 0 1-1-1V5a1 1 0 0 1 1-1h10', Rules: 'M4 6h10M18 6h2M4 12h3M11 12h9M4 18h8M16 18h4M16 4v4M9 10v4M14 16v4', History: 'M4 12a8 8 0 1 0 2.5-5.8L4 8.5M4 4v4.5h4.5M12 8v4.5l3 1.8', Preferences: 'M12 15a3 3 0 1 0 0-6 3 3 0 0 0 0 6zM12 3v3M12 18v3M3 12h3M18 12h3M5.6 5.6l2.2 2.2M16.2 16.2l2.2 2.2M18.4 5.6l-2.2 2.2M7.8 16.2l-2.2 2.2'};
const PAGES = Object.keys(NAV), nav = $('#nav'), thin = d => ico(d).replace('2.4', '1.7');
nav.innerHTML = PAGES.map((n, i) => `<button data-go="${n}" title="${n} (Ctrl+${i + 1})">${thin(NAV[n])}<span>${n}</span><b></b></button>`).join('');
async function go(page) { S.page = page; $('#main').scrollTop = 0; draw(true); $('#main').focus({preventScroll: true}); }
nav.onclick = e => { const b = e.target.closest('button'); if (b) go(b.dataset.go); };
addEventListener('keydown', e => {
  if (sheet.open || intro.style.display !== 'none' || !(e.ctrlKey || e.metaKey)) return;
  if (PAGES[e.key - 1]) { e.preventDefault(); go(PAGES[e.key - 1]); }
  else if (e.key === 'f') { e.preventDefault(); if (S.page !== 'History') go('History'); $('#find').focus(); }
});
/* a row that leaves closes the gap behind it */
async function leave(e) {
  if (!e || calm) return;
  e.classList.add('leave');
  await e.animate([{height: e.offsetHeight + 'px', opacity: 1}, {height: 0, minHeight: 0, paddingBlock: 0, opacity: 0}], {duration: 200, easing: 'ease-out', fill: 'forwards'}).finished;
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
const watched = () => D.settings.watch_dirs.map(base).join(', ');
const TYPES = {year: 'by year', month: 'by month', subject: 'by subject', semester: 'by semester', academic_year: 'by academic year', document_type: 'by type'};
function describe(r) {
  const c = r.conditions, what = [...c.document_types, ...c.subjects, ...c.keywords, ...c.extensions.map(e => '.' + e), c.academic_year, c.semester].filter(Boolean);
  const to = [r.destination.root && base(r.destination.root), ...r.destination.group_by.map(g => g[0] === '=' ? g.slice(1) : TYPES[g] || 'by ' + g.replace(/_/g, ' '))].filter(Boolean).join(', ');
  return `${what.length ? capital(what.join(', ').replace(/_/g, ' ')) : 'Every file'}${to ? `, to ${to}` : ''}${r.keep_original_name ? ', keeping the name' : ''}`;
}
const bar = (title, sub, tools = '') => `<header><div><h1>${title}</h1>${sub ? `<p>${sub}</p>` : ''}</div><div class="tools">${tools}</div></header>`;
const when = t => { const d = day(t); return d === 'Today' ? time(t) : d === 'Yesterday' ? `Yesterday, ${time(t)}` : new Date(t).toLocaleDateString('en-GB', {day: 'numeric', month: 'short', year: 'numeric'}); };
const table = (cols, rows, empty) => `<div class="grid"><table><thead><tr>${cols.map(c => `<th${c[1] ? ` class="${c[1]}"` : ''}>${c[0]}</th>`).join('')}</tr></thead><tbody>${rows || `<tr class="none"><td colspan="${cols.length}">${empty}</td></tr>`}</tbody></table></div>`;
const move = h => `<tr data-move="${esc(h.operation_id)}" tabindex="0"><td class="main"><b>${esc(base(h.destination_path))}</b></td><td class="wide soft">${esc(base(h.original_path))}</td><td class="mid">${h.status === 'success' ? esc(h.folder) : `<span class="soft">${h.status === 'undone' ? 'Undone' : 'Not moved'}</span>`}</td><td class="time soft">${when(h.timestamp)}</td><td class="act">${h.can_undo ? `<button class="link" data-undo="${esc(h.operation_id)}">Undo</button>` : ''}</td></tr>`;
const MOVES = [['Name', 'main'], ['Was called', 'wide'], ['Folder', 'mid'], ['When', 'time'], ['', 'act']];
const pages = {
  Dashboard() {
    const o = D.overview, w = D.review.length, all = o.automatic + o.by_user, most = Math.max(1, ...o.folders.map(f => f.count));
    return bar('Dashboard', o.untouched ? `${plural(o.untouched, 'older file')} in ${esc(watched())} not sorted yet` : `${esc(watched())} is up to date`, o.untouched ? `<button class="btn" id="plan">Preview</button><button class="btn go" id="sort"><i></i><span>Sort ${plural(o.untouched, 'file')}</span></button>` : '') +
`<div class="strip"><button data-open="filed"><span>Filed this week</span><b>${o.filed}</b></button><button data-go="Review"><span>Waiting for you</span><b>${w}</b></button><button data-open="undone"><span>Undone</span><b>${o.undone}</b></button><div><span>Sorted without asking</span><b>${all ? pct(o.automatic / all) + '%' : '–'}</b></div></div>
<div class="two"><section class="box"><h2>Files a day</h2><svg id="chart" role="img" aria-label="Files sorted each day: ${o.days.map(d => d.count).join(', ')}"></svg></section>
<section class="box"><h2>Folders this week</h2>${o.folders.slice(0, 6).map(f => `<button class="fold" data-folder="${esc(f.path)}" title="${esc(f.path)}"><span>${esc(f.name)}</span><i><u style="width:${f.count / most * 100}%"></u></i><b>${f.count}</b></button>`).join('') || `<p class="empty">Save a file to ${esc(watched())} and its folder shows up here.</p>`}</section></div>
<h2 class="over">Latest</h2>${table(MOVES, D.history.slice(0, 8).map(move).join(''), 'Files that SortSense moves are listed here.')}`;
  },
  Review() {
    const l = D.review, sel = picked(), c = sel[0], many = sel.length > 1;
    if (!l.length) return bar('Review', 'Files without any clue wait here for you') + '<div class="blank"><h2>Nothing to check</h2><p>Every file has found its folder.</p></div>';
    const d = many ? S.bulk ??= {path: null, folder: null} : draft(c), choices = [...new Map([[d.path, d.folder], ...(many ? [] : [[c.destination, c.folder]]), ...D.folders.map(f => [f.path, f.name])].filter(f => f[0])).entries()];
    const why = many ? [] : [...c.evidence, ...c.warnings.filter(w => !/^(Confidence |Nothing in this file says)/.test(w))].map(say).filter(Boolean);
    return bar('Review', `${plural(l.length, 'file')} waiting. Select several with Ctrl or Shift.`, `<button class="btn" id="everything">Select all</button>`) +
`<div class="desk"><div class="grid" id="queue" tabindex="0" role="listbox" aria-multiselectable="true" aria-label="Files waiting">${l.map(r => `<div role="option" data-id="${r.id}" aria-selected="${S.sel.has(r.id)}"><b>${esc(r.original_name)}</b><small>${r.error ? '<span class="warn">Not moved</span>' : r.folder ? esc(r.folder) + '?' : 'No folder yet'}</small></div>`).join('')}</div>
<section class="box side"><h2>${many ? plural(sel.length, 'file') + ' selected' : esc(c.original_name)}</h2>${many ? '' : `<label>Name<input class="in" id="name" value="${esc(d.name)}" autocomplete="off" spellcheck="false"></label>`}
<label>Folder<span class="pair"><select class="in" id="place"><option value="">Choose a folder…</option>${choices.map(([p, n]) => `<option value="${esc(p)}"${p === d.path ? ' selected' : ''}>${esc(n)}</option>`).join('')}</select><button class="btn" id="other">Browse…</button></span></label><small class="path">${d.path ? esc(d.path) : ''}</small>
${many ? '<p class="soft">They keep their suggested names.</p>' : `<h3>What SortSense saw</h3><p class="soft">${why.map(esc).join('<br>') || 'Nothing it could use.'}</p>${c.error ? `<p class="warn" role="alert">Not moved: ${esc(c.error)}</p>` : ''}`}
<div class="acts"><button class="btn go" id="file"><span>File ${many ? sel.length + ' files' : 'it'}</span></button><button class="btn" id="leave">Leave where ${many ? 'they are' : 'it is'}</button></div></section></div>`;
  },
  Rules() {
    return bar('Rules', 'Say what you want in your own words. The higher rule wins.', '<button class="btn" id="plan">Preview on my files</button>') +
`<form class="add"><input class="in" id="rule" placeholder="Put electricity bills in Utilities by year" aria-label="New rule" autocomplete="off" maxlength="2000"><button class="btn go"><span>Add rule</span></button></form><p class="note" id="note" role="status"></p>
<ol class="grid" id="rules">${D.rules.map(r => `<li class="item ${r.enabled ? '' : 'off'}" data-id="${esc(r.id)}"><button class="grip" data-k="grip-${esc(r.id)}" title="Drag to reorder" aria-label="Move ${esc(r.rule_name)}. Use the arrow keys.">${GRIP}</button><b>${esc(r.raw_instruction || r.rule_name)}</b><small>${esc(describe(r))}</small><div class="r">${r.enabled ? '' : '<button class="btn" data-on>Turn on</button>'}<button class="btn del" aria-label="Delete ${esc(r.rule_name)}"><i></i><span>Delete</span></button></div></li>`).join('') || '<li class="empty">No rules yet. SortSense goes by your folders and what each file says.</li>'}</ol>`;
  },
  History() {
    return bar('History', 'Every move can be taken back', `<div class="seg">${['All', 'Filed', 'Undone'].map(f => `<button data-f="${f}" aria-pressed="${f === S.filter}">${f}</button>`).join('')}</div><input class="in find" id="find" type="search" placeholder="Search (Ctrl+F)" aria-label="Find a file" value="${esc(S.find)}" autocomplete="off">`) + `<div id="log">${log()}</div>`;
  },
  Preferences() {
    const s = D.settings, o = (k, t, d) => `<label class="check"><input type="checkbox" data-opt="${k}" ${s[k] ? 'checked' : ''}><span>${t}<small>${d}</small></span></label>`, env = Object.keys(s.set_by_environment).length;
    return bar('Preferences', `Changes are saved as you make them.${env ? ' Some are set by this computer\'s environment and return at the next start.' : ''}`) + `<div class="form">
<h2>Sorting</h2><div>${o('auto_organize', 'File on its own', 'When off, every file waits for you.')}${o('ocr', 'Read scans and photos', 'Finds the text inside pictures.')}<label class="slide"><span>Ask me below <b id="lim">${pct(s.confidence_threshold)}%</b> sure</span><input type="range" id="limit" min="10" max="95" value="${pct(s.confidence_threshold)}"></label></div>
<h2>Watched folders</h2><div>${s.watch_dirs.map(d => `<div class="folder"><span>${esc(d)}</span>${s.watch_dirs.length > 1 ? `<button class="link" data-drop="${esc(d)}" aria-label="Stop watching ${esc(d)}">Remove</button>` : ''}</div>`).join('')}<button class="btn" id="addWatch">Add folder…</button></div>
<h2>Local AI</h2><div>${o('enable_ai', 'Ask a local AI when unsure', 'Optional. SortSense works fully without it.')}${s.enable_ai ? `<p id="ai" class="soft" role="status">Checking…</p><form id="aiForm"><label>Model<input class="in" id="model" value="${esc(s.gemma_model)}" autocomplete="off"></label><label>Ollama address<input class="in" id="host" value="${esc(s.ollama_host)}" autocomplete="off"></label><button class="btn">Save</button></form>` : ''}</div></div>`;
  }};
function log() {
  const q = S.find.trim().toLowerCase(), l = D.history.filter(h => (S.filter === 'All' || (S.filter === 'Undone' ? h.status === 'undone' : h.status === 'success')) && (!q || [h.original_path, h.destination_path, h.rule_name].some(t => String(t || '').toLowerCase().includes(q))));
  return table(MOVES, l.slice(0, S.shown).map(move).join(''), q ? 'No file matches.' : 'Nothing here yet.') + (l.length > S.shown ? '<button class="btn" id="more">Show older</button>' : '');
}
const draft = c => S.drafts[c.id] ??= {name: c.proposed_name, path: c.destination, folder: c.folder};
S.sel = new Set();
/* the selected files that still wait; the first one when nothing is selected */
function picked() {
  const l = D.review.filter(r => S.sel.has(r.id)), sel = l.length ? l : D.review.slice(0, 1);
  S.sel = new Set(sel.map(r => r.id));
  return sel;
}

function draw() {
  const m = $('#main'), a = document.activeElement, keep = m.contains(a) && (a.id ? '#' + CSS.escape(a.id) : a.dataset.k && `[data-k="${CSS.escape(a.dataset.k)}"]`), deep = $('#queue')?.scrollTop;
  m.innerHTML = pages[S.page](); m.dataset.page = S.page;
  if (deep && $('#queue')) $('#queue').scrollTop = deep;
  if (keep) $(keep)?.focus({preventScroll: true});
  $$('button', nav).forEach(b => { b.toggleAttribute('aria-current', b.dataset.go === S.page); $('b', b).textContent = b.dataset.go === 'Review' && D.review.length || ''; });
  $('#watching').setAttribute('aria-checked', D.status.running); $('#watching').title = D.status.running ? 'Click to pause' : 'Click to resume';
  $('#watchtext').textContent = D.status.running ? `Watching ${watched()}` : 'Paused';
  $('#state').textContent = D.status.busy ? `Working on ${plural(D.status.busy, 'file')}` : D.review.length ? `${plural(D.review.length, 'file')} waiting for you` : 'Ready';
  $('#ver').textContent = 'SortSense ' + D.app.version;
  $$('[data-go]', m).forEach(b => b.onclick = () => go(b.dataset.go)); bindMoves(m);
  $$('tr[data-move]', m).forEach(r => r.onkeydown = e => { if (e.key === 'Enter' && e.target === r) r.click(); });
  if ($('#plan')) $('#plan').onclick = openPlan;
  ({Dashboard: dashboard, Review: review, Rules: rules, History: history_, Preferences: prefs})[S.page](m);
}

function dashboard(m) {
  if ($('#sort')) $('#sort').onclick = e => sortAll(e.currentTarget);
  $('[data-open=filed]').onclick = () => openList('Latest files', D.history.filter(h => h.status === 'success'), 'Files that SortSense moves will be listed here.');
  $('[data-open=undone]').onclick = () => openList('Undone moves', D.history.filter(h => h.status === 'undone'), 'When you undo a move, SortSense leaves that file alone. It will be listed here.');
  $$('[data-folder]').forEach(b => b.onclick = () => openList(base(b.dataset.folder), D.history.filter(h => h.status === 'success' && parent(h.destination_path) === b.dataset.folder)));
  $$('[data-undo]', m).forEach(b => b.onclick = e => { e.stopPropagation(); b.disabled = true; undo([byId(b.dataset.undo)]); });
  chart();
}
function chart() {
  const s = $('#chart'); if (!s) return;
  const days = D.overview.days, v = days.map(d => d.count), w = s.clientWidth, H = 176, max = Math.max(4, Math.ceil(Math.max(...v) / 4) * 4), L = 12 + String(max).length * 7, slot = (w - L) / 7, y = n => 16 + (1 - n / max) * (H - 42);
  const name = i => i === 6 ? 'Today' : new Date(days[i].date + 'T12:00').toLocaleDateString('en', {weekday: 'short'}), wide = Math.min(44, slot * .6);
  s.innerHTML = [0, .5, 1].map(f => `<line x1="${L}" x2="${w}" y1="${y(max * f)}" y2="${y(max * f)}"/><text x="0" y="${y(max * f) + 4}">${max * f}</text>`).join('') +
    v.map((n, i) => { const x = L + slot * (i + .5); return `<g><title>${plural(n, 'file')}, ${name(i)}</title><rect x="${x - wide / 2}" y="${n ? y(n) : y(0) - 1}" width="${wide}" height="${n ? y(0) - y(n) : 1}" ${i === 6 ? 'class="now"' : ''}/>${n ? `<text x="${x}" y="${y(n) - 5}" text-anchor="middle" class="n">${n}</text>` : ''}<text x="${x}" y="${H - 5}" text-anchor="middle">${name(i)}</text></g>`; }).join('');
}
new ResizeObserver(() => D.status && chart()).observe($('#main'));

/* ---- review: a list and its details; one decision can cover many files ---- */
function review() {
  const q = $('#queue'); if (!q) return;
  const sel = picked(), many = sel.length > 1, d = many ? S.bulk : draft(sel[0]), ids = D.review.map(r => r.id);
  const show = id => $(`[data-id="${id}"]`, q)?.scrollIntoView({block: 'nearest'});
  $$('[role=option]', q).forEach(o => o.onclick = e => {
    const id = +o.dataset.id;
    if (e.shiftKey && S.last) { const [a, b] = [ids.indexOf(S.last), ids.indexOf(id)].sort((x, y) => x - y); S.sel = new Set(ids.slice(a, b + 1)); }
    else if (e.ctrlKey || e.metaKey) { S.sel.has(id) ? S.sel.delete(id) : S.sel.add(id); S.last = id; }
    else { S.sel = new Set([id]); S.last = id; }
    draw(); $('#queue').focus({preventScroll: true});
  });
  q.onkeydown = e => {
    const step = {ArrowUp: -1, ArrowDown: 1}[e.key];
    if (step) { e.preventDefault(); const id = ids[clamp(ids.indexOf(S.last ?? sel[0].id) + step, 0, ids.length - 1)]; e.shiftKey ? S.sel.add(id) : S.sel = new Set([id]); S.last = id; draw(); $(`#queue [data-id="${id}"]`).scrollIntoView({block: 'nearest'}); }
    else if (e.key === 'a' && (e.ctrlKey || e.metaKey)) { e.preventDefault(); $('#everything').click(); }
    else if (e.key === 'Enter') decide(true); else if (e.key === 'Delete') decide(false);
  };
  $('#everything').onclick = () => { S.sel = new Set(ids); draw(); $('#queue').focus({preventScroll: true}); };
  if ($('#name')) $('#name').oninput = e => d.name = e.target.value;
  const pick = (path, folder) => { d.path = path || null; d.folder = folder; draw(); };
  $('#place').onchange = e => pick(e.target.value, e.target.selectedOptions[0].textContent);
  $('#other').onclick = async e => { e.preventDefault(); S.held = true; const p = await chooseFolder(d.path || D.settings.sorted_base_dir); S.held = false; if (p) pick(p, base(p)); };
  const decide = async file => {
    if (S.held) return;
    if (file && !d.path) { toast('Choose a folder first'); return $('#place').focus(); }
    if (file && !many && !d.name.trim()) { toast('Give the file a name first'); return $('#name').focus(); }
    S.held = true; $('#file').disabled = $('#leave').disabled = true;
    const next = ids.find((id, i) => i > ids.indexOf(sel.at(-1).id)), done = []; let why;
    for (const c of sel) try { done.push(await (file ? post(`review/${c.id}/approve`, {name: many ? c.proposed_name : d.name, destination: d.path}) : post(`review/${c.id}/reject`))); delete S.drafts[c.id]; } catch (e) { why = e.message; }
    S.held = false; S.bulk = null; S.sel = new Set(next ? [next] : []); S.last = next;
    await attempt(() => refresh()); $('#queue')?.focus({preventScroll: true}); if (next) $(`#queue [data-id="${next}"]`)?.scrollIntoView({block: 'nearest'});
    if (why) toast(why);
    if (!done.length) return;
    if (file) toast(`${done.length > 1 ? plural(done.length, 'file') + ' filed' : 'Filed'} in ${done[0].folder}`, 'Undo', () => undo(done.map(r => byId(r.operation_id)).filter(Boolean)));
    else toast(done.length > 1 ? `${plural(done.length, 'file')} left where they are` : `${sel[0].original_name} stays where it is`, 'Undo', async () => { for (const c of done) await attempt(() => post(`review/${c.id}/reopen`)); await refresh(); });
  };
  $('#file').onclick = () => decide(true); $('#leave').onclick = () => decide(false);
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
      g.onpointermove = ev => { const dy = ev.clientY - y0; li.style.transform = `translateY(${dy}px)`; j = clamp(i + Math.round(dy / H), 0, items.length - 1); items.forEach((o, k) => { if (o !== li) o.style.transform = `translateY(${k > i && k <= j ? -H : k < i && k >= j ? H : 0}px)`; }); };
      g.onpointerup = g.onpointercancel = () => { g.onpointermove = g.onpointerup = g.onpointercancel = null; li.style.transition = 'transform .3s ' + spring; li.style.transform = `translateY(${(j - i) * H}px)`; setTimeout(() => { S.held = false; reorder(r, j); }, calm ? 0 : 260); };
    };
  });
}
function history_(m) {
  const bind = () => { bindMoves(m); $$('[data-undo]', m).forEach(b => b.onclick = e => { e.stopPropagation(); b.disabled = true; undo([byId(b.dataset.undo)]); }); if ($('#more')) $('#more').onclick = () => { S.shown += 200; again(); }; }, again = () => { $('#log').innerHTML = log(); bind(); };
  bind();
  $('#find').oninput = e => { S.find = e.target.value; S.shown = 100; again(); };
  $$('[data-f]').forEach(b => b.onclick = () => { S.filter = b.dataset.f; S.shown = 100; draw(); });
}
const AI = {gemma_active: 'Ready. It helps when SortSense is unsure.', model_missing: 'Ollama is running, but this model is not installed. SortSense carries on without it.', ollama_unavailable: 'Ollama is not running. SortSense carries on without it.', request_failed: 'The last request failed. SortSense carries on without it.', not_included: 'This copy of SortSense was built without AI support. It carries on without it.'};
async function change(values, quiet) { const s = await attempt(() => api('PATCH', 'settings', values)); await attempt(() => refresh()); if (s && !quiet) toast('Saved'); return s; }
const bindOptions = r => $$('[data-opt]', r).forEach(b => b.onchange = () => change({[b.dataset.opt]: b.checked}, true));
function prefs() {
  const s = D.settings;
  bindOptions($('#main'));
  $('#limit').oninput = e => $('#lim').textContent = e.target.value + '%';
  $('#limit').onchange = e => change({confidence_threshold: e.target.value / 100}, true);
  $$('[data-drop]').forEach(b => b.onclick = () => change({watch_dirs: s.watch_dirs.filter(d => d !== b.dataset.drop)}));
  $('#addWatch').onclick = async () => { const p = await chooseFolder(s.watch_dirs[0]); if (p) change({watch_dirs: [...s.watch_dirs, p]}); };
  if ($('#ai')) { get('ai').then(r => { if ($('#ai')) $('#ai').textContent = AI[r.state] || ''; }).catch(() => {}); $('#aiForm').onsubmit = e => { e.preventDefault(); change({gemma_model: $('#model').value, ollama_host: $('#host').value}); }; }
}

/* ---- new versions arrive by themselves; the user only hears that one is ready ---- */
let told = null;
async function lookForUpdate() {
  const u = await get('app/update').catch(() => null);
  if (u?.state === 'ready' && told !== u.version) { told = u.version; toast(`SortSense ${u.version} is ready`, u.needs_password ? 'Install' : 'Restart now', () => attempt(() => post('app/update/install'))); }
  if (!u || u.installed) setTimeout(lookForUpdate, 60000);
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
$('#watching').onclick = async e => { const b = e.currentTarget, on = b.getAttribute('aria-checked') !== 'true'; b.setAttribute('aria-checked', on); await attempt(() => post(on ? 'watch/start' : 'watch/stop')); await attempt(() => refresh()); };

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
$('#start').onclick = async () => { const b = $('#start'); if (b.classList.contains('go2')) return; b.classList.add('go2'); b.style.translate = '0 0'; post('app/welcomed').catch(() => {}); await wait(520); const r = b.getBoundingClientRect(); enter(r.right - 34, r.top + 33); };
$('#replay').onclick = () => play(true);

/* A file dropped on the window must not replace the app with its contents */
for (const t of ['dragover', 'drop']) addEventListener(t, e => e.preventDefault());
$('#main').onscroll = e => { if (e.target.scrollLeft) e.target.scrollLeft = 0; };   // a dragged card must not pull the page along
$('#main').tabIndex = -1; $('#main').style.outline = 'none';
(async () => {
  D.app = await get('app/state'); await load(); remember(); theme(D.settings.theme); await document.fonts.ready;
  draw(true); play(D.app.first_run); post('app/ready').catch(() => {}); setTimeout(poll, 1500); lookForUpdate();
})().catch(() => { intro.style.display = 'none'; $('#main').innerHTML = '<h1>SortSense could not start</h1><p style="margin-top:14px">Close this window and open it again. If this keeps happening, the reason is in the file sortsense.log in the .sortsense folder of your user folder.</p>'; });
}
