// KonkanBite Owners: register places, manage menus and answer booking requests.
import { api, auth } from './api.js';
import { $, $$, esc, toast, cap, prettyArea, openModal } from './util.js';

const main = $('#main');
let OPT = null;
const options = async () => (OPT ||= await api('/api/owner/options'));
const parseHash = () => { const [path, qs] = (location.hash.slice(1) || '/').split('?'); return { path: path || '/', query: new URLSearchParams(qs || '') }; };

// ---------------- shell ----------------
function renderNav() {
  const u = auth.user, { path } = parseHash();
  const link = (href, label) => `<a href="#${href}" class="${path === href || (href === '/places' && path.startsWith('/place')) ? 'active' : ''}">${label}</a>`;
  const links = u ? link('/', 'Bookings') + link('/places', 'My places') + link('/emails', 'Emails') : '';
  const right = u ? `<span class="avatar" title="${esc(u.email)}" aria-hidden="true">${esc((u.name || '?')[0].toUpperCase())}</span><button class="link" id="logout">Sign out</button>` : '';
  $('#nav').innerHTML = `<div class="nav-in"><a class="brand" href="#/"><span style="font-size:1.6rem">\uD83C\uDF7D\uFE0F</span><span>KonkanBite<small>Owners &middot; Goa</small></span></a>
    <button class="burger" id="burger" aria-label="Menu">\u2630</button><nav class="links" id="links" aria-label="Main">${links}${right}</nav></div>`;
  $('#burger').addEventListener('click', () => $('#links').classList.toggle('open'));
  $$('#links a').forEach((a) => a.addEventListener('click', () => $('#links').classList.remove('open')));
  const lo = $('#logout'); if (lo) lo.addEventListener('click', () => { auth.clear(); renderNav(); location.hash = '#/login'; });
}
api('/api/site').then((s) => { $('#footer').innerHTML = `<div class="wrap"><div><strong style="color:#fff">KonkanBite Owners</strong><br>Register your place and manage table bookings.</div><div class="small">Looking to book a table instead? <a href="${esc(s.tourist_url)}" style="color:#fff">Visitor website</a></div></div>`; }).catch(() => {});

// ---------------- login / register ----------------
function login(root) {
  let mode = 'up';
  const draw = () => {
    root.innerHTML = `<div class="wrap page"><div class="page-head"><span class="eyebrow">For restaurant owners</span><h1 style="font-size:2.4rem">List your place on KonkanBite</h1>
      <p>Restaurants, cafes, shacks, bakeries, thali houses and local food places across Goa can register for free. Visitors then see you in the booking list and you accept or decline each request here.</p></div>
      <div class="card auth-card"><div class="tabs" style="display:flex"><button class="${mode === 'up' ? 'on' : ''}" data-m="up" style="flex:1">Register</button><button class="${mode === 'in' ? 'on' : ''}" data-m="in" style="flex:1">Sign in</button></div>
      <form id="af">${mode === 'up' ? '<div class="field"><label class="f" for="a-name">Your name</label><input class="inp" id="a-name" required maxlength="80" autocomplete="name"></div>' : ''}
      <div class="field"><label class="f" for="a-mail">Email${mode === 'up' ? ' (booking requests are sent here)' : ''}</label><input class="inp" id="a-mail" type="email" required autocomplete="email"></div>
      ${mode === 'up' ? '<div class="field"><label class="f" for="a-phone">Phone (optional)</label><input class="inp" id="a-phone" type="tel" maxlength="32"></div>' : ''}
      <div class="field"><label class="f" for="a-pw">Password${mode === 'up' ? ' (8+ characters)' : ''}</label><input class="inp" id="a-pw" type="password" required minlength="${mode === 'up' ? 8 : 1}" autocomplete="${mode === 'up' ? 'new-password' : 'current-password'}"></div>
      <button class="btn lg" style="width:100%">${mode === 'up' ? 'Create owner account' : 'Sign in'}</button></form></div></div>`;
    $$('[data-m]', root).forEach((b) => b.addEventListener('click', () => { mode = b.dataset.m; draw(); }));
    $('#af', root).addEventListener('submit', async (e) => {
      e.preventDefault(); const btn = $('button.btn', e.target); btn.disabled = true;
      try {
        const body = { email: $('#a-mail', root).value, password: $('#a-pw', root).value };
        if (mode === 'up') { body.name = $('#a-name', root).value; body.phone = $('#a-phone', root).value; } else body.audience = 'owner';
        const r = await api(`/api/auth/${mode === 'up' ? 'register-owner' : 'login'}`, { method: 'POST', body });
        auth.set(r.token, r.user); toast(`Welcome, ${r.user.name.split(' ')[0]}!`, 'ok');
        location.hash = mode === 'up' ? '#/place/new' : '#/';
      } catch (err) { toast(err.message, 'err'); btn.disabled = false; }
    });
  };
  draw();
}

// ---------------- bookings dashboard ----------------
async function dashboard(root) {
  const [s, venues] = await Promise.all([api('/api/owner/summary'), api('/api/owner/venues')]);
  if (!venues.length) {
    root.innerHTML = `<div class="wrap page"><div class="empty"><div class="big">\uD83C\uDF7D\uFE0F</div><h2>Add your first place</h2><p>Register your restaurant, cafe or local food place so visitors can book a table.</p><a class="btn" href="#/place/new">Add my place</a></div></div>`;
    return;
  }
  let status = 'pending', venue = '';
  root.innerHTML = `<div class="wrap page"><div class="page-head"><span class="eyebrow">Bookings</span><h1 style="font-size:2.4rem">Hello, ${esc(s.owner.name.split(' ')[0])}</h1>
    <p>Bookings made by visitors for your ${s.venues} place${s.venues > 1 ? 's' : ''}. Accepting or declining emails the guest a PDF with the result.</p></div>
    ${s.smtp ? '' : '<div class="notice warn" style="margin-bottom:14px">Email sending is not set up on this server yet, so guests will not receive emails. The server admin must fill in the SMTP_* lines in .env.</div>'}
    <div class="kpis owner"><div class="kpi"><b>${s.counts.pending}</b><span>waiting for you</span></div><div class="kpi"><b>${s.counts.confirmed}</b><span>confirmed</span></div><div class="kpi"><b>${s.counts.rejected + s.counts.cancelled}</b><span>declined or cancelled</span></div></div>
    <form class="filters" id="bf" style="margin-top:18px"><div><label class="f" for="b-st">Show</label><select class="inp" id="b-st"><option value="pending">Waiting for you</option><option value="confirmed">Confirmed</option><option value="rejected">Declined</option><option value="cancelled">Cancelled</option><option value="">All</option></select></div>
    <div><label class="f" for="b-v">Place</label><select class="inp" id="b-v"><option value="">All my places</option>${venues.map((v) => `<option value="${esc(v.id)}">${esc(v.name)}</option>`).join('')}</select></div></form><div id="b-list"></div></div>`;
  const draw = async () => {
    const list = $('#b-list', root); list.innerHTML = '<div class="skeleton"></div>';
    try {
      const rows = await api('/api/owner/bookings', { params: { status, venue_id: venue } });
      list.innerHTML = rows.length ? `<div class="grid g2">${rows.map((b) => `<article class="card"><div class="row" style="justify-content:space-between"><h3 style="margin:0">${esc(b.venue_name)}</h3><span class="status ${esc(b.status)}">${esc(b.status)}</span></div>
        <div class="muted small">${esc(b.reference)}</div><ul class="clean" style="margin:12px 0"><li>\uD83D\uDCC5 ${esc(b.date)} at ${esc(b.time)}</li><li>\uD83D\uDC65 ${b.party_size} guest${b.party_size > 1 ? 's' : ''}</li><li>\uD83D\uDC64 ${esc(b.guest_name)}</li>
        <li>\u2709\uFE0F ${esc(b.guest_email)}</li>${b.guest_phone ? `<li>\uD83D\uDCDE ${esc(b.guest_phone)}</li>` : ''}${b.notes ? `<li>\uD83D\uDCDD ${esc(b.notes)}</li>` : ''}${b.restaurant_message ? `<li>\uD83D\uDCAC You: ${esc(b.restaurant_message)}</li>` : ''}</ul>
        ${b.status === 'pending' ? `<div class="row"><button class="btn sm" data-d="confirm" data-id="${b.id}">Accept</button><button class="btn danger sm" data-d="reject" data-id="${b.id}">Decline</button></div>` : ''}</article>`).join('')}</div>`
        : '<div class="empty"><div class="big">\uD83D\uDCEC</div>No bookings here yet.</div>';
      $$('[data-d]', list).forEach((btn) => btn.addEventListener('click', () => decide(btn.dataset.id, btn.dataset.d, () => dashboard(root))));
    } catch (e) { list.innerHTML = `<div class="notice bad">${esc(e.message)}</div>`; }
  };
  $('#b-st', root).value = status;
  $('#bf', root).addEventListener('change', () => { status = $('#b-st', root).value; venue = $('#b-v', root).value; draw(); });
  $('#bf', root).addEventListener('submit', (e) => e.preventDefault());
  draw();
}

function decide(id, decision, done) {
  const m = openModal(decision === 'confirm' ? 'Accept this booking' : 'Decline this booking', `<div class="field"><label class="f" for="d-msg">Message to the guest (optional)</label><textarea class="inp" id="d-msg" maxlength="300" placeholder="${decision === 'confirm' ? 'We look forward to seeing you' : 'Sorry, we are fully booked at that time'}"></textarea></div><div class="row"><button class="btn ${decision === 'confirm' ? '' : 'danger'}" id="d-go">${decision === 'confirm' ? 'Accept' : 'Decline'}</button></div>`, { narrow: true });
  $('#d-go', m.el).addEventListener('click', async (e) => {
    e.target.disabled = true;
    try { await api(`/api/owner/bookings/${id}/decision`, { method: 'POST', body: { decision, message: $('#d-msg', m.el).value } }); m.close(); toast('Done. The guest is being emailed.', 'ok'); done(); } catch (err) { toast(err.message, 'err'); e.target.disabled = false; }
  });
}

// ---------------- places ----------------
async function places(root) {
  const list = await api('/api/owner/venues');
  root.innerHTML = `<div class="wrap page"><div class="row" style="justify-content:space-between;align-items:flex-end"><div class="page-head" style="margin:0"><span class="eyebrow">My places</span><h1 style="font-size:2.4rem">Restaurants, cafes and local places</h1></div><a class="btn" href="#/place/new">+ Add a place</a></div>
    ${list.length ? `<div class="grid g2" style="margin-top:22px">${list.map((v) => `<article class="card"><div class="row" style="justify-content:space-between"><h3 style="margin:0">${esc(v.name)}</h3><span class="chip ${v.active ? 'green' : ''}">${v.active ? 'Visible to visitors' : 'Hidden'}</span></div>
      <div class="muted small">${esc(prettyArea(v.area))} &middot; ${esc(cap(v.type))} &middot; ${esc(v.open)}\u2013${esc(v.close)} &middot; ${v.capacity} seats/hour</div>
      <p class="small" style="margin:10px 0">${v.menu.length} menu item${v.menu.length === 1 ? '' : 's'} &middot; ${v.pending_bookings} booking${v.pending_bookings === 1 ? '' : 's'} waiting</p>
      <div class="row"><a class="btn soft sm" href="#/place/${esc(v.id)}">Edit</a>${v.active ? `<button class="btn ghost sm" data-hide="${esc(v.id)}">Hide</button>` : `<button class="btn ghost sm" data-show="${esc(v.id)}">Show again</button>`}</div></article>`).join('')}</div>`
      : '<div class="empty" style="margin-top:22px"><div class="big">\uD83C\uDF7D\uFE0F</div>You have not added a place yet.</div>'}</div>`;
  $$('[data-hide]', root).forEach((b) => b.addEventListener('click', async () => { if (!confirm('Hide this place from visitors? Existing bookings stay.')) return; try { await api(`/api/owner/venues/${b.dataset.hide}`, { method: 'DELETE' }); places(root); } catch (e) { toast(e.message, 'err'); } }));
  $$('[data-show]', root).forEach((b) => b.addEventListener('click', async () => { try { await api(`/api/owner/venues/${b.dataset.show}/activate`, { method: 'POST' }); places(root); } catch (e) { toast(e.message, 'err'); } }));
}

async function placeForm(root, id) {
  const opt = await options();
  const v = id === 'new' ? { name: '', area: '', type: 'restaurant', cuisines: ['Goan'], meals: ['lunch', 'dinner'], open: '09:00', close: '22:00', closed_days: [], capacity: 20, description: '', address: '', phone: '', website: '', contact_email: auth.user.email, lat: null, lng: null, google_cid: '', rating: null, menu: [], sustainability: [], accepting_bookings: true } : await api(`/api/owner/venues/${id}`);
  const state = { menu: v.menu.map((m) => ({ ...m })), ev: v.sustainability.map((e) => ({ criterion: e.criterion, evidence: e.evidence })), geo: { latitude: v.lat, longitude: v.lng, google_cid: v.google_cid || '', rating: v.rating } };
  const dishName = (d) => (opt.dishes.find((x) => x.id === d) || {}).name || d;
  root.innerHTML = `<div class="wrap page"><div class="page-head"><span class="eyebrow">${id === 'new' ? 'Add a place' : 'Edit place'}</span><h1 style="font-size:2.4rem">${id === 'new' ? 'Register your place' : esc(v.name)}</h1></div>
    <form id="pf" class="stack" style="max-width:820px">
    <div class="card"><h3>Find it on Google (optional)</h3><p class="small muted">Search your place by name to fill in the address, phone and website with real details.</p>
      <div class="row"><input class="inp grow" id="lk-q" placeholder="e.g. your restaurant name"><button class="btn soft" type="button" id="lk-go">Search</button></div><div id="lk-out"></div></div>
    <div class="card"><h3>About the place</h3>
      <div class="field"><label class="f" for="p-name">Name</label><input class="inp" id="p-name" required minlength="2" maxlength="160" value="${esc(v.name)}"></div>
      <div class="grid2"><div class="field"><label class="f" for="p-area">Area in Goa</label><select class="inp" id="p-area" required><option value="">Choose\u2026</option>${opt.areas.map((a) => `<option value="${a.id}" ${a.id === v.area ? 'selected' : ''}>${esc(a.name)} (${esc(a.region)})</option>`).join('')}</select></div>
      <div class="field"><label class="f" for="p-type">Type</label><select class="inp" id="p-type">${opt.types.map((t) => `<option ${t === v.type ? 'selected' : ''}>${esc(t)}</option>`).join('')}</select></div></div>
      <div class="field"><label class="f" for="p-addr">Address</label><input class="inp" id="p-addr" maxlength="400" value="${esc(v.address)}"></div>
      <div class="grid2"><div class="field"><label class="f" for="p-phone">Phone</label><input class="inp" id="p-phone" maxlength="40" value="${esc(v.phone)}"></div><div class="field"><label class="f" for="p-web">Website</label><input class="inp" id="p-web" maxlength="255" value="${esc(v.website)}"></div></div>
      <div class="field"><label class="f" for="p-mail">Email for booking requests</label><input class="inp" id="p-mail" type="email" maxlength="255" value="${esc(v.contact_email)}"></div>
      <div class="field"><label class="f" for="p-cu">Cuisines (comma separated)</label><input class="inp" id="p-cu" value="${esc(v.cuisines.join(', '))}"></div>
      <div class="field"><label class="f" for="p-desc">Description</label><textarea class="inp" id="p-desc" maxlength="1000">${esc(v.description)}</textarea></div></div>
    <div class="card"><h3>Hours and seats</h3>
      <div class="grid2"><div class="field"><label class="f" for="p-open">Opens</label><input class="inp" id="p-open" type="time" required value="${esc(v.open)}"></div><div class="field"><label class="f" for="p-close">Closes</label><input class="inp" id="p-close" type="time" required value="${esc(v.close)}"></div></div>
      <div class="field"><span class="f">Meals you serve</span><div class="checks">${opt.meals.map((m) => `<label><input type="checkbox" name="meal" value="${m}" ${v.meals.includes(m) ? 'checked' : ''}> ${cap(m)}</label>`).join('')}</div></div>
      <div class="field"><span class="f">Closed on</span><div class="checks">${opt.weekdays.map((d) => `<label><input type="checkbox" name="closed" value="${d}" ${v.closed_days.includes(d) ? 'checked' : ''}> ${d}</label>`).join('')}</div></div>
      <div class="field"><label class="f" for="p-cap">Seats you can give to bookings per hour</label><input class="inp" id="p-cap" type="number" min="1" max="500" value="${v.capacity}"></div>
      <label class="switch"><input type="checkbox" id="p-acc" ${v.accepting_bookings ? 'checked' : ''}> <span>Accepting online bookings</span></label></div>
    <div class="card"><h3>Menu</h3><p class="small muted">Optional but helpful: visitors can filter by diet and the AI planner can include you. Pick a documented Goan dish or add your own item.</p><div id="menu-rows"></div>
      <div class="row"><select class="inp" id="m-dish"><option value="">Add a Goan dish\u2026</option>${opt.dishes.map((d) => `<option value="${d.id}">${esc(d.name)}</option>`).join('')}</select><button class="btn soft" type="button" id="m-add-dish">Add dish</button><button class="btn ghost" type="button" id="m-add-own">+ Own item</button></div></div>
    <div class="card"><h3>Sustainability (optional)</h3><p class="small muted">Only claim what you can back up. Each claim needs a short note and is shown as stated by you.</p><div id="ev-rows"></div><button class="btn ghost" type="button" id="ev-add">+ Add a claim</button></div>
    <div class="row"><button class="btn lg">${id === 'new' ? 'Register my place' : 'Save changes'}</button><a class="btn ghost" href="#/places">Cancel</a></div></form></div>`;
  const drawMenu = () => {
    $('#menu-rows', root).innerHTML = state.menu.length ? state.menu.map((m, i) => m.dish_id
      ? `<div class="rowgrid"><div><span class="small muted">Goan dish</span><div><strong>${esc(dishName(m.dish_id))}</strong></div></div><div><label class="f">Price \u20B9</label><input class="inp" data-i="${i}" data-k="price" type="number" min="0" value="${m.price}"></div><div></div><div></div><button class="btn ghost sm" type="button" data-rm="${i}">Remove</button></div>`
      : `<div class="rowgrid menu6"><div><label class="f">Item name</label><input class="inp" data-i="${i}" data-k="name" maxlength="120" value="${esc(m.name || '')}"></div><div><label class="f">Price \u20B9</label><input class="inp" data-i="${i}" data-k="price" type="number" min="0" value="${m.price ?? 0}"></div>
        <div><label class="f">Diet</label><select class="inp" data-i="${i}" data-k="diet">${['vegan', 'vegetarian', 'eggetarian', 'pescatarian', 'non_veg'].map((d) => `<option ${d === (m.diet || 'non_veg') ? 'selected' : ''} value="${d}">${d.replace('_', '-')}</option>`).join('')}</select></div>
        <div><label class="f">Spice 1-5</label><input class="inp" data-i="${i}" data-k="spice" type="number" min="1" max="5" value="${m.spice || 2}"></div><div><label class="f">Course</label><select class="inp" data-i="${i}" data-k="category">${opt.categories.map((c) => `<option ${c === (m.category || 'main') ? 'selected' : ''}>${c}</option>`).join('')}</select></div><button class="btn ghost sm" type="button" data-rm="${i}">Remove</button></div>`).join('') : '<p class="small muted">No menu items yet.</p>';
  };
  const drawEv = () => {
    $('#ev-rows', root).innerHTML = state.ev.map((e, i) => `<div class="rowgrid ev"><select class="inp" data-ei="${i}" data-ek="criterion">${opt.criteria.map((c) => `<option value="${c.id}" ${c.id === e.criterion ? 'selected' : ''}>${esc(c.label)}</option>`).join('')}</select><input class="inp" data-ei="${i}" data-ek="evidence" maxlength="300" placeholder="e.g. fish bought daily from the Panjim market" value="${esc(e.evidence)}"><button class="btn ghost sm" type="button" data-erm="${i}">Remove</button></div>`).join('');
  };
  drawMenu(); drawEv();
  $('#pf', root).addEventListener('input', (e) => {
    const t = e.target;
    if (t.dataset.k !== undefined) { const i = +t.dataset.i, k = t.dataset.k; state.menu[i][k] = (k === 'price' || k === 'spice') ? Number(t.value) : t.value; }
    if (t.dataset.ek !== undefined) state.ev[+t.dataset.ei][t.dataset.ek] = t.value;
  });
  $('#pf', root).addEventListener('click', (e) => {
    const t = e.target.closest('button'); if (!t) return;
    if (t.dataset.rm !== undefined) { state.menu.splice(+t.dataset.rm, 1); drawMenu(); }
    if (t.dataset.erm !== undefined) { state.ev.splice(+t.dataset.erm, 1); drawEv(); }
  });
  $('#m-add-dish', root).addEventListener('click', () => { const d = $('#m-dish', root).value; if (!d) return; if (!state.menu.some((m) => m.dish_id === d)) state.menu.push({ dish_id: d, price: 250 }); $('#m-dish', root).value = ''; drawMenu(); });
  $('#m-add-own', root).addEventListener('click', () => { state.menu.push({ name: '', price: 200, diet: 'non_veg', spice: 2 }); drawMenu(); });
  $('#ev-add', root).addEventListener('click', () => { state.ev.push({ criterion: opt.criteria[0].id, evidence: '' }); drawEv(); });

  $('#lk-go', root).addEventListener('click', async () => {
    const q = $('#lk-q', root).value.trim() || $('#p-name', root).value.trim(); const out = $('#lk-out', root);
    if (!q) { out.innerHTML = '<div class="notice warn" style="margin-top:8px">Type the name of your place first.</div>'; return; }
    out.innerHTML = '<div class="skeleton" style="margin-top:8px"></div>';
    try {
      const r = await api('/api/owner/lookup', { params: { q, area: $('#p-area', root).value } });
      if (r.error) { out.innerHTML = `<div class="notice warn" style="margin-top:8px">${esc(r.error)}</div>`; return; }
      out.innerHTML = r.places.length ? r.places.map((p, i) => `<button type="button" class="lookup-hit" data-hit="${i}"><strong>${esc(p.name)}</strong>${p.rating ? ` \u2605 ${p.rating}` : ''}<div class="small muted">${esc(p.address)}${p.phone ? ' &middot; ' + esc(p.phone) : ''}</div></button>`).join('') : '<div class="notice info" style="margin-top:8px">No match found. Fill the form in by hand.</div>';
      $$('[data-hit]', out).forEach((b) => b.addEventListener('click', () => {
        const p = r.places[+b.dataset.hit];
        $('#p-name', root).value = p.name; $('#p-addr', root).value = p.address || ''; $('#p-phone', root).value = p.phone || ''; $('#p-web', root).value = p.website || '';
        state.geo = { latitude: p.lat ?? null, longitude: p.lng ?? null, google_cid: p.cid || '', rating: p.rating ?? null };
        out.innerHTML = '<div class="notice ok" style="margin-top:8px">Details filled in. Check them, then choose the area and hours below.</div>';
      }));
    } catch (e) { out.innerHTML = `<div class="notice bad" style="margin-top:8px">${esc(e.message)}</div>`; }
  });

  $('#pf', root).addEventListener('submit', async (e) => {
    e.preventDefault(); const btn = $('button.btn.lg', root); btn.disabled = true;
    const body = { name: $('#p-name', root).value.trim(), area: $('#p-area', root).value, type: $('#p-type', root).value, address: $('#p-addr', root).value.trim(), phone: $('#p-phone', root).value.trim(),
      website: $('#p-web', root).value.trim(), contact_email: $('#p-mail', root).value.trim(), cuisines: $('#p-cu', root).value.split(',').map((x) => x.trim()).filter(Boolean), description: $('#p-desc', root).value.trim(),
      open: $('#p-open', root).value, close: $('#p-close', root).value, meals: $$('[name=meal]:checked', root).map((x) => x.value), closed_days: $$('[name=closed]:checked', root).map((x) => x.value),
      capacity: Number($('#p-cap', root).value), accepting_bookings: $('#p-acc', root).checked, ...state.geo,
      menu: state.menu.filter((m) => m.dish_id || (m.name || '').trim()).map((m) => (m.dish_id ? { dish_id: m.dish_id, price: m.price } : { name: m.name, price: m.price, diet: m.diet || 'non_veg', spice: m.spice || 2, category: m.category || 'main' })),
      sustainability: state.ev.filter((x) => (x.evidence || '').trim().length >= 3) };
    try {
      if (id === 'new') await api('/api/owner/venues', { method: 'POST', body }); else await api(`/api/owner/venues/${id}`, { method: 'PUT', body });
      toast(id === 'new' ? 'Your place is now listed. Visitors can book it.' : 'Saved', 'ok'); location.hash = '#/places';
    } catch (err) { toast(err.message, 'err'); btn.disabled = false; }
  });
}

// ---------------- emails ----------------
async function emails(root) {
  const rows = await api('/api/owner/notifications');
  root.innerHTML = `<div class="wrap page"><div class="page-head"><span class="eyebrow">Emails</span><h1 style="font-size:2.4rem">Booking emails</h1><p>Status is always truthful: <strong>sent</strong> = accepted by the mail server, <strong>failed</strong> = will be retried, <strong>logged only</strong> = email sending is not set up on the server.</p></div>
    ${rows.length ? `<div class="stack">${rows.map((n) => `<div class="card flat"><div class="row" style="justify-content:space-between"><strong>${esc(n.subject)}</strong><span class="status ${esc(n.status)}">${esc(n.status.replace('_', ' '))}</span></div><div class="small muted">To ${esc(n.recipient)} (${esc(n.audience)}) &middot; ${esc(n.ref)}</div>${n.error ? `<p class="small muted">${esc(n.error)}</p>` : ''}</div>`).join('')}</div>` : '<p class="muted">No emails yet.</p>'}</div>`;
}

// ---------------- router ----------------
let token = 0;
async function route() {
  const my = ++token, { path } = parseHash(), u = auth.user;
  if (!u || u.role !== 'restaurant') { if (u) auth.clear(); renderNav(); main.innerHTML = ''; login(main); return; }
  if (path === '/login') { location.replace('#/'); return; }
  renderNav();
  main.innerHTML = '<div class="wrap page"><div class="skeleton"></div></div>';
  try {
    if (path === '/') await dashboard(main);
    else if (path === '/places') await places(main);
    else if (path.startsWith('/place/')) { await placeForm(main, decodeURIComponent(path.slice(7))); }
    else if (path === '/emails') await emails(main);
    else await dashboard(main);
    if (my === token) window.scrollTo({ top: 0 });
  } catch (e) { if (my === token) main.innerHTML = `<div class="wrap page"><div class="notice bad"><strong>Something went wrong.</strong> ${esc(e.message)}</div></div>`; }
}
window.addEventListener('hashchange', route);
route();
