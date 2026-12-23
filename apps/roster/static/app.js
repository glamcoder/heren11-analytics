'use strict';
{
const $ = id => document.getElementById(id);
const copy = o => JSON.parse(JSON.stringify(o));
const esc = s => String(s).replace(/[&<>"']/g, c => `&#${c.charCodeAt(0)};`);
const q = s => CSS.escape(s);

// ---------- data ----------
// A draft: p = everyone shown {id, n, last, u: number, on: plays}, cap = person id, lib = person ids, coach = person id.
let S = null;        // { relation, canSave, defs, m: [...] }, each with server data, saved draft and working draft
let cur = 0, last = null, tool = 'play', flash = '', fails = [], busy = false;

const T = () => cur < 0 ? S.defs : S.m[cur];
const D = () => T().draft;
const P = id => D().p.find(x => x.id === id);
const on = d => d.p.filter(x => x.on);
const label = (d, x) => d.p.some(y => y !== x && y.n === x.n) && x.last ? `${x.n} ${x.last.split(' ').pop()[0]}` : x.n;
const nameOf = (t, id) => { const x = t.draft.p.find(y => y.id === id); return x ? label(t.draft, x) : t.names[id] || 'Someone'; };

function fromTeam(team) {
  const p = team.players.map(x => ({ id: x.person, n: x.first, last: x.last, u: x.number, on: x.playing }));
  p.sort((a, b) => (a.u ?? 1000) - (b.u ?? 1000) || a.n.localeCompare(b.n));
  return { p, cap: team.players.find(x => x.captain && x.playing)?.person ?? null,
    lib: team.players.filter(x => x.libero && x.playing).map(x => x.person),
    coach: team.officials.find(x => x.role === 'COACH' && x.active)?.person ?? null };
}

const fromDefaults = team => {
  const d = fromTeam(team);
  return { ...d, p: d.p.filter(x => x.on) };
};

/** The match roster, plus the default players who aren't on it, shown as not playing. */
function fromMatch(m, defaults) {
  const base = fromDefaults(defaults.team);
  if (!m.filled) return base;
  const d = fromTeam(m.team);
  d.p.push(...base.p.filter(x => !d.p.some(y => y.id === x.id)).map(x => ({ ...x, on: false })));
  d.p.sort((a, b) => (a.u ?? 1000) - (b.u ?? 1000) || a.n.localeCompare(b.n));
  return d;
}

const when = new Intl.DateTimeFormat('en-GB', { timeZone: 'Europe/Amsterdam', weekday: 'long', day: 'numeric', month: 'long', hour: '2-digit', minute: '2-digit' });
const part = (iso, o) => new Intl.DateTimeFormat('en-GB', { timeZone: 'Europe/Amsterdam', ...o }).format(new Date(iso));

const people = team => Object.fromEntries([...team.players, ...team.officials].map(x => [x.person, x.first]));
const coachesOf = (...teams) => [...new Set(teams.flatMap(t => t.officials.filter(o => o.role === 'COACH').map(o => o.person)))];

function matchEntry(m, defaults) {
  const saved = fromMatch(m, defaults);
  return { data: m, saved, draft: copy(saved), names: { ...people(defaults.team), ...people(m.team) },
    coaches: coachesOf(defaults.team, m.team) };
}
function defaultsEntry(d) {
  const saved = fromTeam(d.team);
  return { data: d, saved, draft: copy(saved), names: people(d.team), coaches: coachesOf(d.team) };
}

// ---------- rules (the server checks them again) ----------
const SQUADS = [[5, 0], ...[6, 7, 8, 9, 10, 11, 12].flatMap(r => [0, 1, 2].filter(l => r !== 12 || l !== 1).map(l => [r, l]))];

function issue(t) {
  const d = t.draft, a = on(d), count = {};
  a.forEach(x => { count[x.u] = (count[x.u] || 0) + 1; });
  if (a.some(x => !(x.u >= 1 && x.u <= 999))) return { tool: 'nums', t: 'A shirt number is missing.' };
  const twice = Object.keys(count).find(k => count[k] > 1);
  if (twice) return { tool: 'nums', t: `Two players have number ${twice}.` };
  if (!a.some(x => x.id === d.cap)) return { tool: 'cap', t: 'Choose a captain who is playing.' };
  const l = a.filter(x => d.lib.includes(x.id)).length, r = a.length - l, ok = t.data.squads || SQUADS;
  if (ok.some(s => s[0] === r && s[1] === l)) return null;
  const sizes = ok.filter(s => s[1] === l).map(s => s[0]), min = Math.min(...sizes), libs = `${l} libero${l === 1 ? '' : 's'}`;
  if (!sizes.length) return { tool: 'lib', t: `Nevobo doesn’t allow ${libs}. Leave two at most.` };
  if (r < min) return { tool: 'play', t: `Too few players: with ${libs} Nevobo needs at least ${min} others.` };
  if (l === 0) return { tool: 'lib', t: `${r} players is too many without a libero. Choose one, or leave someone out.` };
  return { tool: l === 1 ? 'lib' : 'play', t: `Nevobo doesn't allow ${r} players plus ${libs}. ${l === 1 ? 'Choose a second libero, or leave' : 'Leave'} someone out.` };
}

function changes(t) {
  const a = t.saved, b = t.draft, out = [];
  for (const x of b.p) {
    const y = a.p.find(z => z.id === x.id), n = label(b, x);
    if (!y) { if (x.on) out.push(`${n} added`); continue; }
    if (x.on !== y.on) out.push(`${n} ${x.on ? 'playing' : 'not playing'}`);
    if (x.on && x.u !== y.u) out.push(`${n} number ${x.u || 'missing'}`);
  }
  for (const y of a.p) if (y.on && !b.p.some(x => x.id === y.id)) out.push(`${label(a, y)} not playing`);
  const libs = d => d.lib.filter(id => d.p.find(x => x.id === id)?.on).sort().join();
  if (a.cap !== b.cap) out.push(b.cap ? `${nameOf(t, b.cap)} captain` : 'no captain');
  if (libs(a) !== libs(b)) out.push(libs(b) ? `${libs(b).split(',').map(id => nameOf(t, id)).join(' and ')} libero` : 'no libero');
  if (a.coach !== b.coach) out.push(b.coach ? `${nameOf(t, b.coach)} coach` : 'no coach');
  return out;
}

const payload = t => ({ players: on(t.draft).map(x => ({ person: x.id, number: x.u, captain: t.draft.cap === x.id, libero: t.draft.lib.includes(x.id) })), coach: t.draft.coach });

// ---------- drawing ----------
const HINT = { play: 'Tap anyone who can’t play.', cap: 'Tap the captain.', lib: 'Tap up to two liberos. Tap again to remove.', nums: 'Change a number for this match.', coach: 'Tap who coaches. A player can coach too.' };
const CUT = document.querySelector('#cut path').getAttribute('d');
const shirt = stripe => `<svg viewBox="0 0 100 94" aria-hidden="true"><path class="c1" d="${CUT}"/><g clip-path="url(#cut)"><path class="c2" d="M5 23Q28 20 47 25 66 28 84 8V94H73Q80 66 75 48 69 31 48 30 28 26 5 29Z"/><path class="c3" d="M5 0H86L84 10Q66 27 47 24 28 19 5 23ZM84 8H100V50H84Z"/><path class="c4" d="M35 3Q40 12 50 12T65 3"/></g><path class="eg" d="${CUT}"/>${stripe ? '<path class="stripe" d="M30 78h31v5H30z"/>' : ''}</svg>`;

function drawNav() {
  $('nav').innerHTML = S.m.map((t, i) => {
    const m = t.data, info = m.broken ? 'can’t be read' : changes(t).length ? '<span class="dirty">not saved</span>' : m.filled ? `${on(t.saved).length} playing` : 'no roster yet';
    return `<button data-i="${i}" aria-current="${i === cur}"><span class="day">${part(m.start, { day: 'numeric' })}</span><span><b>${esc(m.opponent)}</b><small>${part(m.start, { month: 'short' })}, ${info}</small></span></button>`;
  }).join('');
  drawMore();
}

/** Show an arrow on each side that has more matches to scroll to. */
function drawMore() {
  const n = $('nav');
  $('prev').hidden = n.scrollLeft < 2;
  $('next').hidden = n.scrollLeft > n.scrollWidth - n.clientWidth - 2;
}

/** DWF should have one coach. If it has more, say so instead of hiding one. */
function coachText() {
  const t = T(), d = D(), all = t.data.team.officials.filter(o => o.role === 'COACH' && o.active);
  return !d.coach ? 'None' : all.length > 1 && d.coach === t.saved.coach ? `${all.length} coaches` : nameOf(t, d.coach);
}

function drawTools() {
  const d = D(), bad = issue(T())?.tool, libs = d.lib.filter(id => P(id)?.on);
  const v = { play: ['Playing', on(d).length], cap: ['Captain', P(d.cap)?.on ? nameOf(T(), d.cap) : 'Choose'],
    lib: ['Libero', libs.length > 1 ? libs.length : libs[0] ? nameOf(T(), libs[0]) : 'None'],
    nums: ['Numbers', bad === 'nums' ? 'Check' : 'Set'], coach: ['Coach', coachText()] };
  $('tools').innerHTML = Object.entries(v).map(([k, [name, value]]) => `<button data-k="${k}" aria-pressed="${k === tool}" class="${bad === k ? 'bad' : ''}">${name}<b>${esc(value)}</b></button>`).join('');
  $('hint').textContent = !T().data.open ? 'This roster can’t be changed here any more.' : cur < 0 && tool === 'nums' ? 'Change a player’s usual number.' : HINT[tool];
}

function clash() {
  const count = {};
  on(D()).forEach(x => { count[x.u] = (count[x.u] || 0) + 1; });
  return x => !x.u || count[x.u] > 1;
}

const plain = (id, mark, name, st, sel) => `<button class="pl plain ${sel ? 'sel' : ''}" data-n="${esc(id)}" aria-pressed="${sel}"><span class="sh">${shirt()}<span class="num">${esc(mark)}</span></span><span class="nm">${esc(name)}</span><span class="st">${st}</span></button>`;

function drawSquad() {
  const t = T(), d = D(), bad = clash(), open = t.data.open && !busy;
  $('tools').hidden = $('hint').hidden = !!t.data.broken;
  if (t.data.broken) { $('squad').innerHTML = ''; return; }
  let h = '';
  if (tool === 'coach') {
    const ids = [...new Set([...t.coaches, ...(d.coach ? [d.coach] : [])])].filter(id => !P(id));
    h = ids.map(id => plain(id, nameOf(t, id)[0], nameOf(t, id), 'Coach', d.coach === id)).join('') + plain('', '–', 'No coach', '', !d.coach);
  }
  h += d.p.map(x => {
    const cap = d.cap === x.id && x.on, lib = d.lib.includes(x.id) && x.on, coach = d.coach === x.id, id = esc(x.id), n = esc(label(d, x));
    const st = [!x.on && 'Not playing', cap && 'Captain', lib && 'Libero', coach && 'Coach'].filter(Boolean).join(', ');
    const pressed = { play: x.on, cap, lib, coach }[tool], sel = tool !== 'play' && pressed;
    const cls = `pl ${x.on ? '' : 'out'} ${lib ? 'lib' : ''} ${sel ? 'sel' : ''}`, tail = `<span class="nm">${n}</span><span class="st">${st}</span>`;
    if (tool === 'nums' && x.on) return `<label class="${cls} ${bad(x) ? 'err' : ''}" data-l="${id}"><span class="sh">${shirt(cap)}<input data-n="${id}" inputmode="numeric" maxlength="3" value="${x.u || ''}" autocomplete="off" aria-label="${n}, shirt number" ${open ? '' : 'disabled'}></span>${tail}</label>`;
    const off = !open || (!x.on && tool !== 'play' && tool !== 'coach');
    return `<button class="${cls} ${off && open ? 'dim' : ''}" data-n="${id}" aria-pressed="${!!pressed}" ${off ? 'aria-disabled="true"' : ''}><span class="sh">${shirt(cap)}<span class="num ${x.u > 99 ? 'w' : ''}">${x.u || ''}</span></span>${tail}</button>`;
  }).join('');
  if (open && (tool === 'play' || tool === 'coach')) h += `<button class="pl out" data-add aria-label="${tool === 'play' ? 'Add player' : 'Someone else coaches'}"><span class="sh">${shirt()}<span class="num">+</span></span><span class="nm">${tool === 'play' ? 'Add' : 'Other'}</span><span class="st"></span></button>`;
  $('squad').innerHTML = h;
}

function drawBar() {
  const t = T(), d = changes(t), bad = issue(t), fresh = cur >= 0 && !t.data.filled, open = t.data.open;
  const list = `${d.slice(0, 3).join(', ')}${d.length > 3 ? ` and ${d.length - 3} more` : ''}`;
  $('msg').className = bad && open ? 'bad' : '';
  $('msg').textContent = busy ? 'Saving to DWF…' : t.data.broken ? 'This match can’t be shown here. Use “Open in DWF”.' : !open ? 'Use DWF for changes to this match.' : bad ? bad.t
    : d.length ? `${fresh ? 'Defaults, with ' : ''}${list}` : flash
    || (fresh ? 'Team defaults, not on the match form yet.' : 'Saved in DWF');
  $('undo').hidden = !open || !d.length;
  $('save').hidden = !open || (bad ? bad.tool === tool && tool !== 'nums' : !S.canSave || (!d.length && !fresh));
  $('save').textContent = bad ? 'Show me' : cur < 0 ? 'Save defaults' : fresh ? 'Save roster' : `Save ${d.length} change${d.length === 1 ? '' : 's'}`;
  for (const x of ['undo', 'save', 'reset', 'reload', 'out']) $(x).disabled = busy;
  $('btns').hidden = $('undo').hidden && $('save').hidden;
}

function draw() {
  const a = document.activeElement?.dataset || {}, key = ['n', 'k', 'i'].find(k => a[k] !== undefined);
  const again = key && `[data-${key}="${q(a[key])}"]`, m = T().data;
  $('h').textContent = cur < 0 ? 'Team defaults' : m.opponent;
  $('sub').innerHTML = cur < 0 ? 'For matches without a roster yet.' : `${when.format(new Date(m.start)).replace(' at ', ', ')}, ${m.home ? 'home' : 'away'}${m.place ? `<span class="place">, ${esc(m.place)}</span>` : ''}`;
  $('reset').hidden = cur < 0 || !m.open;
  $('mats').setAttribute('aria-pressed', cur >= 0);
  $('defs').setAttribute('aria-pressed', cur < 0);
  $('strip').hidden = cur < 0;
  $('dwf').href = cur < 0 ? 'https://dwf.nevobo.nl/team' : m.url;
  $('off').hidden = S.canSave;
  $('uid').textContent = S.relation ? `Your relatienummer is ${S.relation}.` : '';
  $('fails').hidden = !fails.length;
  $('fails').innerHTML = fails.length ? `<p>DWF didn’t confirm:</p><ul>${fails.map(f => `<li>${esc(f)}</li>`).join('')}</ul><small>The roster below is what DWF has now.</small>` : '';
  drawNav(); drawTools(); drawSquad(); drawBar();
  if (again) document.querySelector(again)?.focus({ preventScroll: true });
}

function show(id) {
  for (const x of ['signin', 'wait', 'app']) $(x).hidden = x !== id;
  $('tabs').hidden = id !== 'app';
}

function go(i) {
  if (busy) return;
  if (cur >= 0) last = S.m[cur].data.id;
  cur = i; tool = 'play'; flash = ''; fails = [];
  draw();
  const b = document.querySelector('.nav [aria-current=true]'), n = $('nav');
  if (b) n.scrollLeft = b.offsetLeft - n.offsetLeft - 64;
}

// ---------- talking to the server ----------
async function api(path, body) {
  let r;
  try {
    r = await fetch(path, body ? { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body) } : {});
  } catch { throw { error: 'The roster app can’t be reached. Check your connection.' }; }
  const data = await r.json().catch(() => ({ error: 'The roster app gave an unexpected answer. Reload the page.' }));
  if (r.ok) return data;
  if (r.status === 401) signIn(path === '/api/state' && !S ? '' : 'Your session ended. Sign in again; your unsaved changes are kept.');
  throw { status: r.status, ...data };
}

function signIn(why) {
  $('dlg').open && $('dlg').close();
  $('why').textContent = why || '';
  show('signin');
  $('user').focus();
}

/** An empty match starts from the defaults. If those changed, keep only what the person changed themselves. */
function rebase(mine, was, now) {
  const find = (d, id) => d.p.find(x => x.id === id), pick = (a, b, c) => a !== b ? a : c;
  const p = now.p.map(x => {
    const m = find(mine, x.id), w = find(was, x.id);
    return m ? { ...x, on: pick(m.on, w?.on, x.on), u: pick(m.u, w?.u, x.u) } : { ...x };
  });
  p.push(...mine.p.filter(x => !find(was, x.id) && !find(now, x.id)));
  return { p, cap: pick(mine.cap, was.cap, now.cap), coach: pick(mine.coach, was.coach, now.coach),
    lib: p.map(x => x.id).filter(id => pick(mine.lib.includes(id), was.lib.includes(id), now.lib.includes(id))) };
}

/**
 * Carry an unsaved draft over to fresh data, unless DWF's side changed. People who joined the
 * roster or the defaults since then are added to the draft, so nobody is left out unseen.
 */
let dropped = false;
function carry(now, before) {
  if (!before || !changes(before).length) return now;
  if (before.data.team.rev !== now.data.team.rev || before.data.filled !== now.data.filled) { dropped = true; return now; }
  const d = now.data.filled === false ? rebase(before.draft, before.saved, now.saved) : before.draft;
  d.p.push(...copy(now.saved.p.filter(x => !d.p.some(y => y.id === x.id))));
  return { ...now, draft: d, names: { ...before.names, ...now.names }, coaches: [...new Set([...now.coaches, ...before.coaches])] };
}

/** Load everything again; see carry() for unsaved drafts. */
async function load() {
  show('wait');
  $('wait').innerHTML = '<p>Loading the rosters from DWF…</p>';
  let data;
  try { data = await api('/api/state'); } catch (e) {
    if (e.status !== 401) {
      $('wait').innerHTML = `<p>${esc(e.error)}</p><p><button class="link" id="again">Try again</button></p>`;
      $('again').onclick = load;
    }
    return;
  }
  const old = S?.account === data.account ? S : null; // someone else's drafts are not yours
  const was = old && cur >= 0 ? old.m[cur]?.data.id : null;
  dropped = false;
  S = { account: data.account, relation: data.relation, canSave: data.canSave, defs: carry(defaultsEntry(data.defaults), old?.defs),
    m: data.matches.map(m => carry(matchEntry(m, data.defaults), old?.m.find(x => x.data.id === m.id))) };
  if (!old || cur >= 0) cur = S.m.length ? Math.max(0, S.m.findIndex(t => t.data.id === was)) : -1;
  $('mats').hidden = !S.m.length;
  flash = dropped ? 'DWF changed since you last loaded this, so unsaved changes there were dropped.' : ''; fails = [];
  show('app');
  draw();
}

const ISSUES = { CAPTAIN_REQUIRED: 'a captain is needed', CAPTAIN_MULTIPLE: 'there is more than one captain', DUPLICATE_SHIRT_NUMBERS: 'two players share a number', INVALID_COMBINATION: 'this mix of players and liberos isn’t allowed', MORE_PLAYERS_REQUIRED: 'there are too few players' };

/** Put fresh server data in place of the current one. */
function accept(r) {
  if (r.defaults) {
    S.defs = r.match ? carry(defaultsEntry(r.defaults), S.defs) : defaultsEntry(r.defaults);
    S.m = S.m.map(t => carry(matchEntry(t.data, r.defaults), t));
  }
  if (r.match) {
    const i = S.m.findIndex(t => t.data.id === r.match.id), now = matchEntry(r.match, S.defs.data);
    S.m[i] = r.defaults ? carry(now, S.m[i]) : now;
  }
}

async function save() {
  const bad = issue(T());
  if (bad) {
    tool = bad.tool; draw();
    const x = document.querySelector('.err input');
    if (x) { x.focus(); x.scrollIntoView({ block: 'center' }); }
    return;
  }
  const t = T(), body = { draft: payload(t), rev: t.data.team.rev, filled: t.data.filled, defaultsRev: S.defs.data.team.rev };
  busy = true; fails = []; draw();
  try {
    const r = await api(cur < 0 ? '/api/defaults' : `/api/matches/${t.data.id}`, body);
    accept(r);
    fails = r.results.filter(x => !x.ok).map(x => x.text);
    const notes = r.issues.map(i => ISSUES[i] || i);
    flash = fails.length ? `${r.results.length - fails.length} of ${r.results.length} changes saved.`
      : r.differs ? 'Saved, but the roster also changed in DWF meanwhile. Check it below.'
      : notes.length ? `Saved, but DWF says ${notes.join(' and ')}.`
        : cur < 0 ? 'Defaults saved. Matches without a roster now start from these.' : 'Saved in DWF';
  } catch (e) {
    if (e.match || e.defaults) accept(e);
    if (e.unknown) {
      t.draft.p = t.draft.p.filter(x => x.id !== e.unknown);
      if (t.draft.coach === e.unknown) t.draft.coach = t.saved.coach;
    }
    flash = '';
    busy = false; draw();
    $('msg').className = 'bad'; $('msg').textContent = e.error || 'Something went wrong. Reload the page.';
    return;
  }
  busy = false; draw();
}

// ---------- actions ----------
$('login').onsubmit = async e => {
  e.preventDefault();
  const b = e.target.querySelector('button'), body = { username: $('user').value, password: $('pass').value };
  $('why').textContent = ''; b.disabled = true; b.textContent = 'Signing in…';
  try { await api('/api/login', body); $('pass').value = ''; await load(); }
  catch (err) { $('why').textContent = err.error; $('pass').value = ''; $('pass').focus(); }
  b.disabled = false; b.textContent = 'Sign in';
};
$('out').onclick = async () => { try { await api('/api/logout', {}); } catch (e) { if (e.status !== 401) { $('msg').className = 'bad'; $('msg').textContent = `You’re still signed in. ${e.error}`; return; } } S = null; cur = 0; signIn('You’re signed out.'); };
$('reload').onclick = load;
$('nav').onclick = e => { const b = e.target.closest('button'); if (b) go(+b.dataset.i); };
$('nav').onscroll = drawMore;
new ResizeObserver(drawMore).observe($('nav'));
document.fonts.ready.then(drawMore);
for (const [id, way] of [['prev', -1], ['next', 1]]) $(id).onclick = () => $('nav').scrollBy({
  left: way * ($('nav').clientWidth - 160), behavior: matchMedia('(prefers-reduced-motion:reduce)').matches ? 'auto' : 'smooth' });
$('defs').onclick = () => { if (cur >= 0) go(-1); };
$('mats').onclick = () => { if (cur < 0) go(Math.max(0, S.m.findIndex(t => t.data.id === last))); };
$('tools').onclick = e => { const b = e.target.closest('button'); if (b) { tool = b.dataset.k; draw(); } };
$('squad').onclick = e => {
  const b = e.target.closest('button');
  if (!b || busy || b.getAttribute('aria-disabled')) return;
  if (b.dataset.add !== undefined) return openSearch();
  const id = b.dataset.n, d = D();
  if (!T().data.open) return;
  flash = '';
  if (tool === 'play') P(id).on = !P(id).on;
  if (tool === 'cap') d.cap = id;
  if (tool === 'coach') d.coach = id || null;
  if (tool === 'lib') d.lib = d.lib.includes(id) ? d.lib.filter(x => x !== id) : [...d.lib.filter(x => P(x)?.on), id].slice(-2);
  draw();
};
$('squad').oninput = e => {
  const i = e.target;
  i.value = i.value.replace(/\D/g, '');
  P(i.dataset.n).u = +i.value || null;
  flash = '';
  const bad = clash();
  document.querySelectorAll('[data-l]').forEach(l => l.classList.toggle('err', bad(P(l.dataset.l))));
  drawNav(); drawTools(); drawBar();
};
$('squad').addEventListener('focusin', e => { if (e.target.matches('input')) e.target.select(); });
$('undo').onclick = () => { T().draft = copy(T().saved); flash = ''; fails = []; draw(); };
$('reset').onclick = () => {
  if (busy) return;
  const t = T(), base = fromDefaults(S.defs.data.team);
  // Anyone else on the form stays visible as not playing, so Save shows that they come off.
  base.p.push(...t.saved.p.filter(x => x.on && !base.p.some(y => y.id === x.id)).map(x => ({ ...x, on: false })));
  t.draft = base; flash = 'This roster already matches the defaults.'; fails = [];
  draw();
};
$('save').onclick = save;

let timer, asked = 0;
function openSearch() {
  $('dt').textContent = tool === 'play' ? 'Add a player' : 'Who coaches?';
  $('find').value = ''; $('res').innerHTML = '<p>Type at least 3 letters.</p>';
  $('dlg').showModal();
}
$('find').oninput = () => {
  clearTimeout(timer);
  const text = $('find').value.trim(), mine = ++asked;
  if (text.length < 3) { $('res').innerHTML = '<p>Type at least 3 letters.</p>'; return; }
  timer = setTimeout(async () => {
    $('res').innerHTML = '<p>Searching…</p>';
    let html;
    try {
      const r = await api('/api/search', { q: text, match: cur < 0 ? null : T().data.id });
      const found = r.people.filter(x => tool === 'coach' || !P(x.person)?.on);
      html = found.map(x => `<button data-a="${esc(x.person)}" data-f="${esc(x.first)}" data-s="${esc(x.last)}"><span class="who">${esc(x.first)} ${esc(x.last)}</span></button>`).join('') || '<p>Nobody found. Check the spelling.</p>';
    } catch (e) { html = `<p>${esc(e.error)}</p>`; }
    if (mine === asked) $('res').innerHTML = html;
  }, 350);
};
$('res').onclick = e => {
  const b = e.target.closest('button');
  if (!b) return;
  const { a: id, f: first, s: surname } = b.dataset, t = T(), d = D();
  t.names[id] = first; flash = '';
  $('dlg').close();
  if (tool === 'coach') { d.coach = id; if (!P(id)) t.coaches = [...new Set([...t.coaches, id])]; return draw(); }
  if (P(id)) P(id).on = true; else d.p.push({ id, n: first, last: surname, u: null, on: true });
  if (!P(id).u) tool = 'nums';
  draw();
  document.querySelector(`input[data-n="${q(id)}"]`)?.focus();
};
$('close').onclick = () => $('dlg').close();
addEventListener('beforeunload', e => { if (S && [S.defs, ...S.m].some(t => changes(t).length)) e.preventDefault(); });

load();
}
