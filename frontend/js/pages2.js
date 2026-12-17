// Pages: chat, bookings, profile, login.
import { api, auth, download, getAreas } from './api.js';
import { $, $$, esc, md, toast, inr, cap, uid, prettyArea, openModal } from './util.js';
import { showBookingResult, planView, wirePlan, savePlan } from './components.js';

const SUGGESTIONS = ['I have prawns, coconut, tamarind and red chillies. What can I cook?', 'What goes into xacuti?', 'Plan 3 days in Calangute, vegetarian and sustainable', 'Find a mild vegetarian lunch in Panjim', 'What did I save on my last trip?'];

// ---------------- Chat ----------------
export async function chat(root) {
  let thread = null;
  root.innerHTML = `<div class="wrap page"><div class="chat-shell"><div class="chat-head"><div class="badge-ico" style="width:40px;height:40px;font-size:1.3rem">\uD83E\uDD65</div>
    <div class="grow"><strong>KonkanBite AI</strong><div class="small muted" id="c-status">Your Goan food companion</div></div><button class="btn ghost sm" id="c-new">New chat</button></div>
    <div class="chat-log" id="c-log" aria-live="polite"></div><div class="suggest" id="c-sug"></div>
    <form class="chat-input" id="c-form"><textarea id="c-in" rows="1" maxlength="1500" aria-label="Message" placeholder="Ask about dishes, venues, plans or bookings\u2026"></textarea><button class="btn terra" id="c-send">Send</button></form></div></div>`;
  const log = $('#c-log', root), input = $('#c-in', root), send = $('#c-send', root);
  const scroll = () => { log.scrollTop = log.scrollHeight; };
  const sug = $('#c-sug', root);
  sug.innerHTML = SUGGESTIONS.map((s) => `<button type="button">${esc(s)}</button>`).join('');
  sug.addEventListener('click', (e) => { const b = e.target.closest('button'); if (b) { input.value = b.textContent; submit(); } });

  function addUser(text) { const d = document.createElement('div'); d.className = 'msg user'; d.textContent = text; log.appendChild(d); scroll(); }
  function addBot(content, meta = {}) {
    const d = document.createElement('div'); d.className = 'msg bot';
    const who = providerLabel(meta.provider);
    d.innerHTML = md(content) + (meta.notice ? `<div class="notice warn small" style="margin-top:10px">${esc(meta.notice)}</div>` : '')
      + (meta.plans || []).map((p) => planMini(p)).join('') + (meta.bookings || []).map((b) => bookingMini(b)).join('')
      + (who ? `<div class="meta">${esc(who)}</div>` : '');
    log.appendChild(d);
    $$('[data-open-plan]', d).forEach((btn, i) => btn.addEventListener('click', () => { sessionStorage.setItem('kb_open_plan', JSON.stringify(meta.plans[i])); location.hash = '#/planner'; }));
    $$('[data-save-plan]', d).forEach((btn, i) => btn.addEventListener('click', () => savePlan(meta.plans[i])));
    $$('[data-view-booking]', d).forEach((btn, i) => btn.addEventListener('click', () => showBookingResult(meta.bookings[i], false)));
    scroll();
  }
  function planMini(p) {
    const d1 = p.days[0];
    return `<div class="plan-mini"><div class="ph"><span>${esc(p.title)}</span><span class="chip ${p.verification.verdict === 'PASS' ? 'green' : 'terra'}">Verifier: ${esc(p.verification.verdict)}</span></div>
      <div class="pb">${d1 ? d1.stops.slice(0, 4).map((s) => `<div>${esc(s.time)} <strong>${esc(cap(s.meal))}</strong>: ${esc(s.venue.name)}</div>`).join('') : ''}
      <div class="small muted" style="margin-top:6px">About ${inr(p.totals.est_food_cost_per_person)} per person for ${p.days_count} day(s).</div>
      <div class="row" style="margin-top:8px"><button class="btn sm" data-open-plan>Open full plan</button><button class="btn ghost sm" data-save-plan>Save</button></div></div></div>`;
  }
  function bookingMini(b) {
    return `<div class="plan-mini"><div class="ph"><span>${esc(b.reference)}</span><span class="status ${esc(b.status)}">${esc(b.status)}</span></div>
      <div class="pb">${esc(b.venue_name)} &middot; ${esc(b.date)} ${esc(b.time)} &middot; ${b.party_size} guests
      <div class="row" style="margin-top:8px"><button class="btn sm" data-view-booking>Details</button></div></div></div>`;
  }
  function typing() { const d = document.createElement('div'); d.className = 'msg bot'; d.id = 'typing'; d.innerHTML = '<span class="typing"><i></i><i></i><i></i></span>'; log.appendChild(d); scroll(); }

  async function load() {
    try {
      const h = await api('/api/chat/history');
      thread = h.thread_id;
      if (h.messages.length) { h.messages.forEach((m) => (m.role === 'user' ? addUser(m.content) : addBot(m.content, m.meta))); sug.classList.add('hidden'); }
      else await greet();
    } catch (e) { thread = uid(); addBot('I could not load your earlier chat, but we can start fresh.'); }
  }
  async function greet() {
    try { const w = await api('/api/welcome'); addBot(w.message); } catch { addBot('Hello! Ask me about Goan dishes, venues or a food journey.'); }
  }
  async function submit() {
    const text = input.value.trim();
    if (!text) return;
    input.value = ''; input.style.height = ''; sug.classList.add('hidden'); send.disabled = true;
    addUser(text); typing();
    try {
      const r = await api('/api/chat', { method: 'POST', body: { message: text, thread_id: thread } });
      thread = r.thread_id; $('#typing', root)?.remove(); addBot(r.reply, r);
      $('#c-status', root).textContent = providerLabel(r.provider, true);
    } catch (e) { $('#typing', root)?.remove(); addBot('Sorry, that did not go through: ' + e.message); }
    send.disabled = false; input.focus();
  }
  $('#c-form', root).addEventListener('submit', (e) => { e.preventDefault(); submit(); });
  input.addEventListener('keydown', (e) => { if (e.key === 'Enter' && !e.shiftKey) { e.preventDefault(); submit(); } });
  input.addEventListener('input', () => { input.style.height = 'auto'; input.style.height = Math.min(120, input.scrollHeight) + 'px'; });
  $('#c-new', root).addEventListener('click', async () => { thread = uid(); log.innerHTML = ''; sug.classList.remove('hidden'); await greet(); });
  await load();
  const pre = sessionStorage.getItem('kb_prefill');
  if (pre) { sessionStorage.removeItem('kb_prefill'); input.value = pre; submit(); }
  input.focus();
}

// ---------------- Bookings ----------------
export async function bookings(root) {
  root.innerHTML = '<div class="wrap page"><div class="skeleton"></div></div>';
  const [list, notes] = await Promise.all([api('/api/bookings'), api('/api/notifications')]);
  root.innerHTML = `<div class="wrap page"><div class="page-head"><span class="eyebrow">My bookings</span><h1 style="font-size:2.4rem">Your table bookings</h1>
    <p>A pending request waits for the restaurant owner to accept or decline it. Each booking has a PDF you can download, and the same PDF is emailed to you.</p></div>
    ${list.length ? `<div class="grid g2">${list.map((b) => `<article class="card"><div class="row" style="justify-content:space-between"><h3 style="margin:0">${esc(b.venue_name)}</h3><span class="status ${esc(b.status)}">${esc(b.status)}</span></div>
      <div class="muted small">${esc(b.reference)} &middot; ${esc(prettyArea(b.area))}</div>
      <ul class="clean" style="margin:12px 0"><li>\uD83D\uDCC5 ${esc(b.date)} at ${esc(b.time)}</li><li>\uD83D\uDC65 ${b.party_size} guest${b.party_size > 1 ? 's' : ''}</li>${b.contact_email ? `<li>\u2709\uFE0F ${esc(b.contact_email)}</li>` : ''}${b.notes ? `<li>\uD83D\uDCDD ${esc(b.notes)}</li>` : ''}${b.restaurant_message ? `<li>\uD83D\uDCAC Restaurant: ${esc(b.restaurant_message)}</li>` : ''}</ul>
      <div class="chips">${b.emails.map((e) => `<span class="status ${esc(e.status)}" title="${esc(e.error || e.subject)}">email: ${esc(e.kind.replace('booking_', ''))} \u2013 ${esc(e.status.replace('_', ' '))}</span>`).join('')}</div>
      <div class="row" style="margin-top:12px"><button class="btn soft sm" data-pdf="${esc(b.reference)}">Download PDF</button><button class="btn ghost sm" data-resend="${esc(b.reference)}">Email me the PDF again</button>
      ${['pending', 'confirmed'].includes(b.status) ? `<button class="btn danger sm" data-cancel="${esc(b.reference)}">Cancel booking</button>` : ''}</div></article>`).join('')}</div>`
      : '<div class="empty"><div class="big">\uD83C\uDF7D\uFE0F</div>No bookings yet. Choose a restaurant on <a href="#/book">Book a table</a>.</div>'}
    <h2 style="margin-top:44px;font-size:1.6rem">Emails</h2>
    <div class="notice info" style="margin:10px 0 16px">Status is always truthful: <strong>sent</strong> means the mail server accepted it; <strong>failed</strong> shows the reason and is retried; <strong>logged only</strong> means email sending is not set up on this server, so nothing was delivered.</div>
    ${notes.length ? `<div class="stack">${notes.map((n) => `<details class="card flat"><summary style="cursor:pointer"><strong>${esc(n.subject)}</strong> <span class="status ${esc(n.status)}">${esc(n.status.replace('_', ' '))}</span></summary><pre style="white-space:pre-wrap;font-family:inherit;font-size:.9rem;margin:12px 0 0">${esc(n.body)}</pre>${n.error ? `<p class="small muted">${esc(n.error)}</p>` : ''}</details>`).join('')}</div>` : '<p class="muted">No emails yet.</p>'}</div>`;
  $$('[data-cancel]', root).forEach((b) => b.addEventListener('click', async () => {
    if (!confirm('Cancel this booking?')) return;
    try { await api(`/api/bookings/${b.dataset.cancel}/cancel`, { method: 'POST' }); toast('Booking cancelled', 'ok'); bookings(root); } catch (e) { toast(e.message, 'err'); }
  }));
  $$('[data-pdf]', root).forEach((b) => b.addEventListener('click', async () => { try { await download(`/api/bookings/${b.dataset.pdf}/pdf`); } catch (e) { toast(e.message, 'err'); } }));
  $$('[data-resend]', root).forEach((b) => b.addEventListener('click', async () => {
    b.disabled = true;
    try { const r = await api(`/api/bookings/${b.dataset.resend}/resend`, { method: 'POST' }); toast(`PDF is being emailed to ${r.to}`, 'ok'); setTimeout(() => bookings(root), 2500); } catch (e) { toast(e.message, 'err'); b.disabled = false; }
  }));
}

// ---------------- Profile ----------------
export async function profile(root) {
  const [prof, mem, areas] = await Promise.all([api('/api/profile'), api('/api/memory'), getAreas()]);
  const p = prof.profile;
  root.innerHTML = `<div class="wrap page"><div class="page-head"><span class="eyebrow">My food profile</span><h1 style="font-size:2.4rem">Your preferences &amp; memories</h1>
    <p>KonkanBite remembers your preferences only if you allow it. You can review, change or erase everything here.</p></div>
    <div class="split"><form class="card" id="pf"><label class="switch field" style="background:var(--green-3);padding:12px;border-radius:12px"><input type="checkbox" id="pf-consent" ${prof.consent ? 'checked' : ''}><span><strong>Remember my preferences</strong><br><span class="small muted">Stored in this app's database and used for future visits.</span></span></label>
      <div class="grid2"><div class="field"><label class="f" for="pf-diet">Diet</label><select class="inp" id="pf-diet">${[['none', 'Any'], ['vegetarian', 'Vegetarian'], ['vegan', 'Vegan'], ['eggetarian', 'Vegetarian + egg'], ['pescatarian', 'Pescatarian']].map(([v, l]) => `<option value="${v}" ${v === p.diet ? 'selected' : ''}>${l}</option>`).join('')}</select></div>
      <div class="field"><label class="f" for="pf-area">Usual stay area</label><select class="inp" id="pf-area"><option value="">Not set</option>${areas.map((a) => `<option value="${a.id}" ${a.id === p.base_area ? 'selected' : ''}>${esc(a.name)}</option>`).join('')}</select></div></div>
      <div class="field"><label class="f" for="pf-spice">Max spice: <span id="pf-sv">${p.spice_max}</span>/5</label><input type="range" id="pf-spice" min="1" max="5" value="${p.spice_max}"></div>
      <div class="field"><label class="f" for="pf-budget">Budget per meal (\u20B9)</label><input class="inp" id="pf-budget" type="number" min="0" step="50" value="${p.budget_per_meal || ''}"></div>
      <div class="field"><label class="f" for="pf-ex">Ingredients to avoid</label><input class="inp" id="pf-ex" value="${esc((p.exclusions || []).join(', '))}"></div>
      <div class="field"><label class="f" for="pf-al">Allergies</label><input class="inp" id="pf-al" value="${esc((p.allergies || []).join(', '))}"><div class="small muted">Used as a hard filter. Always confirm with the restaurant too.</div></div>
      <label class="switch field"><input type="checkbox" id="pf-sus" ${p.sustainability_priority ? 'checked' : ''}> <span>Prioritise sustainable venues</span></label>
      <label class="switch field"><input type="checkbox" id="pf-pro" ${p.protein_priority ? 'checked' : ''}> <span>Prioritise protein-rich dishes</span></label>
      <button class="btn" style="width:100%">Save profile</button></form>
    <div class="stack"><div class="card"><h3>Favourite venues</h3>${mem.favorites.length ? `<ul class="clean">${mem.favorites.map((f) => `<li class="row" style="justify-content:space-between"><span>${esc(f.name)} <span class="muted small">${esc(prettyArea(f.area))}</span></span><button class="btn ghost sm" data-unfav="${esc(f.venue_id)}">Remove</button></li>`).join('')}</ul>` : '<p class="muted small">None yet. Tap the heart on a venue.</p>'}</div>
      <div class="card"><h3>Saved trips</h3>${mem.visits.length ? `<ul class="clean">${mem.visits.map((v) => `<li class="row" style="justify-content:space-between"><span>${esc(v.title)}<div class="muted small">${v.days} days &middot; ${esc(v.saved_on || '')}</div></span><span class="row"><button class="btn soft sm" data-open="${v.id}">Open</button><button class="btn ghost sm" data-deltrip="${v.id}">Delete</button></span></li>`).join('')}</ul>` : '<p class="muted small">Plans you save appear here.</p>'}</div>
      <div class="card danger-zone"><h3>Delete my data</h3><p class="small">Erases preferences, favourites, saved trips and chat history. Bookings and their emails are kept for the restaurants' records.</p><button class="btn danger sm" id="pf-del">Delete my data</button></div></div></div></div>`;
  $('#pf-spice', root).addEventListener('input', (e) => { $('#pf-sv', root).textContent = e.target.value; });
  $('#pf', root).addEventListener('submit', async (e) => {
    e.preventDefault();
    try {
      const r = await api('/api/profile', { method: 'PUT', body: { consent: $('#pf-consent', root).checked, profile: {
        diet: $('#pf-diet', root).value, base_area: $('#pf-area', root).value, spice_max: Number($('#pf-spice', root).value), budget_per_meal: Number($('#pf-budget', root).value) || null,
        exclusions: $('#pf-ex', root).value, allergies: $('#pf-al', root).value, sustainability_priority: $('#pf-sus', root).checked, protein_priority: $('#pf-pro', root).checked } } });
      toast(r.saved ? 'Profile saved' : 'Not stored: consent is off', r.saved ? 'ok' : 'info');
    } catch (err) { toast(err.message, 'err'); }
  });
  $$('[data-unfav]', root).forEach((b) => b.addEventListener('click', async () => { await api(`/api/favorites/${b.dataset.unfav}`, { method: 'DELETE' }); profile(root); }));
  $$('[data-deltrip]', root).forEach((b) => b.addEventListener('click', async () => { await api(`/api/itineraries/${b.dataset.deltrip}`, { method: 'DELETE' }); profile(root); }));
  $$('[data-open]', root).forEach((b) => b.addEventListener('click', async () => {
    const all = await api('/api/itineraries'); const it = all.find((x) => String(x.id) === b.dataset.open);
    if (it) { sessionStorage.setItem('kb_open_plan', JSON.stringify(it.plan)); location.hash = '#/planner'; }
  }));
  $('#pf-del', root).addEventListener('click', async () => {
    if (!confirm('Delete your preferences, favourites, saved trips and chat history? This cannot be undone.')) return;
    try { const r = await api('/api/memory', { method: 'DELETE' }); toast('Your data was deleted', 'ok'); profile(root); } catch (e) { toast(e.message, 'err'); }
  });
}

// ---------------- Login ----------------
export function login(root, query) {
  const next = query.get('next') || '/';
  let mode = 'in', ownerUrl = '';
  api('/api/site').then((r) => { ownerUrl = r.owner_url; const l = $('#owner-link', root); if (l) l.href = ownerUrl; }).catch(() => {});
  const draw = () => {
    root.innerHTML = `<div class="wrap page"><div class="card auth-card"><div class="tabs" style="display:flex"><button class="${mode === 'in' ? 'on' : ''}" data-m="in" style="flex:1">Sign in</button><button class="${mode === 'up' ? 'on' : ''}" data-m="up" style="flex:1">Create account</button></div>
      <form id="af">${mode === 'up' ? '<div class="field"><label class="f" for="a-name">Name</label><input class="inp" id="a-name" required maxlength="80" autocomplete="name"></div>' : ''}
      <div class="field"><label class="f" for="a-mail">Email${mode === 'up' ? ' (your booking PDFs are sent here)' : ''}</label><input class="inp" id="a-mail" type="email" required autocomplete="email"></div>
      ${mode === 'up' ? '<div class="field"><label class="f" for="a-phone">Phone (optional)</label><input class="inp" id="a-phone" type="tel" maxlength="32" autocomplete="tel"></div>' : ''}
      <div class="field"><label class="f" for="a-pw">Password${mode === 'up' ? ' (8+ characters)' : ''}</label><input class="inp" id="a-pw" type="password" required minlength="${mode === 'up' ? 8 : 1}" autocomplete="${mode === 'up' ? 'new-password' : 'current-password'}"></div>
      <button class="btn lg" style="width:100%">${mode === 'in' ? 'Sign in' : 'Create account'}</button></form>
      <p class="small muted" style="margin-top:16px">Own a restaurant, cafe or local food place? <a id="owner-link" href="${esc(ownerUrl || '#')}">Register it on the owner website</a>.</p></div></div>`;
    $$('[data-m]', root).forEach((b) => b.addEventListener('click', () => { mode = b.dataset.m; draw(); }));
    $('#af', root).addEventListener('submit', async (e) => {
      e.preventDefault(); const btn = $('button.btn', e.target); btn.disabled = true;
      try {
        const body = { email: $('#a-mail', root).value, password: $('#a-pw', root).value };
        if (mode === 'up') { body.name = $('#a-name', root).value; body.phone = $('#a-phone', root).value; } else body.audience = 'tourist';
        const r = await api(`/api/auth/${mode === 'in' ? 'login' : 'register'}`, { method: 'POST', body });
        auth.set(r.token, r.user); window.dispatchEvent(new Event('kb-auth'));
        toast(`Welcome, ${r.user.name.split(' ')[0]}!`, 'ok');
        location.hash = '#' + next;
      } catch (err) { toast(err.message, 'err'); btn.disabled = false; }
    });
  };
  draw();
}

function providerLabel(p, status = false) {
  if (p === 'live') return status ? 'Live Goa data (Google via Serper + recipe database)' : 'Answered with live Goa data (Google via Serper)';
  if (p === 'local') return status ? 'Goan recipe database (AI model unavailable)' : 'Answered from the Goan recipe database';
  return p ? (status ? `Powered by ${cap(p)}` : `Answered by ${cap(p)}`) : '';
}
