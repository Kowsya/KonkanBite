// Reusable UI pieces: cards, recipe/venue modals, itinerary view, booking modal.
import { api, auth } from './api.js';
import { $, $$, esc, openModal, toast, inr, cap, dietLabel, dietClass, dishIcon, venueIcon, spice, mealIcon, todayISO, uid, prettyArea } from './util.js';

export function dishCard(d) {
  return `<article class="card hover" data-dish="${esc(d.id)}" tabindex="0" role="button" aria-label="Open recipe for ${esc(d.name)}">
    <div class="dish-top"><div class="badge-ico">${dishIcon(d.category)}</div>
      <div><h3 style="margin:0">${esc(d.name)}</h3><div class="muted small">${esc(d.local_name)}</div></div></div>
    <p class="small" style="margin:12px 0">${esc(d.description)}</p>
    <div class="row" style="justify-content:space-between"><div class="chips"><span class="chip ${dietClass(d.diet)}">${dietLabel(d.diet)}</span>
      <span class="chip">${cap(d.category)}</span>${d.protein === 'high' ? '<span class="chip gold">High protein</span>' : ''}</div>${spice(d.spice)}</div>
  </article>`;
}

export async function showRecipe(id) {
  const m = openModal('Loading\u2026', '<div class="skeleton"></div>');
  try {
    const r = await api(`/api/dishes/${id}`);
    $('h3', m.el).textContent = `${r.name}`;
    $('.modal-b', m.el).innerHTML = `
      <div class="recipe-detail">
        <p class="recipe-subtitle">${esc(r.local_name)} <span aria-hidden="true">&middot;</span> Serves ${Number(r.servings) || 1}</p>
        <div class="chips recipe-tags"><span class="chip ${dietClass(r.diet.replace('-', '_'))}">${esc(cap(r.diet))}</span><span class="chip">Spice ${esc(r.spice_level)}</span><span class="chip">${esc(cap(r.protein))} protein</span>
          ${(r.allergens || []).map((a) => `<span class="chip terra">Contains ${esc(a)}</span>`).join('')}</div>
        <p class="recipe-description">${esc(r.description)}</p>
        <p class="recipe-origin"><strong>Origin:</strong> ${esc(r.origin)}</p>
        <div class="ing-cols recipe-ingredients">
          <section class="recipe-ingredient-panel"><h4>Main ingredients</h4><ul class="clean">${(r.main_ingredients || []).map((i) => `<li>${esc(i)}</li>`).join('')}</ul></section>
          <section class="recipe-ingredient-panel"><h4>Spices &amp; masala</h4><ul class="clean">${(r.spices_and_masala || []).map((i) => `<li>${esc(i)}</li>`).join('')}</ul></section>
        </div>
        <section class="recipe-method"><h4>Preparation method</h4><ol class="steps-list">${(r.steps || []).map((step) => `<li>${esc(step)}</li>`).join('')}</ol></section>
        <div class="notice ok recipe-tip"><strong>Kitchen tip:</strong> ${esc(r.tip || 'Taste and adjust the seasoning before serving.')}</div>
        ${r.sustainability_notes?.length ? `<div class="recipe-sustainability"><span class="leaf"></span>${r.sustainability_notes.map(esc).join(' &middot; ')}</div>` : ''}
        ${r.season_note ? `<p class="small muted recipe-season">${esc(r.season_note)}</p>` : ''}
      </div>`;
  } catch (e) { m.close(); toast(e.message, 'err'); }
}

export function labelChips(labels) {
  return (labels || []).map((l) => `<span class="chip green" title="${esc(l.evidence || '')}${l.source ? ' \u2022 ' + esc(l.source) : ''}"><span class="leaf" style="margin:0"></span>${esc(l.label)}</span>`).join('');
}

export function venueCard(v, favs = new Set()) {
  const fav = favs.has(v.id);
  return `<article class="card hover" data-venue="${esc(v.id)}">
    <div class="dish-top"><div class="badge-ico" style="background:var(--terra-3)">${venueIcon(v.type)}</div>
      <div class="grow"><h3 style="margin:0">${esc(v.name)}</h3>
      <div class="muted small">${esc(prettyArea(v.area))} &middot; ${esc(cap(v.type))} &middot; ${esc(v.open)}\u2013${esc(v.close)}${v.rating ? ' &middot; \u2605 ' + v.rating : ''}</div></div>
      <button class="xbtn" data-fav="${esc(v.id)}" aria-label="${fav ? 'Remove from' : 'Add to'} favourites" title="Favourite" style="${fav ? 'background:var(--terra-3);color:var(--terra)' : ''}">${fav ? '\u2665' : '\u2661'}</button></div>
    <p class="small" style="margin:12px 0 8px">${esc(v.description || v.address || '')}</p>${v.address && v.description ? `<div class="small muted" style="margin-bottom:8px">\uD83D\uDCCD ${esc(v.address)}${v.phone ? ' &middot; \uD83D\uDCDE ' + esc(v.phone) : ''}</div>` : ''}
    <div class="chips" style="margin-bottom:8px">${v.meals.map((m) => `<span class="chip">${mealIcon(m)} ${cap(m)}</span>`).join('')}</div>
    <div class="chips" style="margin-bottom:10px">${labelChips(v.labels) || '<span class="small muted">No sustainability evidence recorded</span>'}</div>
    ${v.menu_count ? `<div class="small"><strong>Suitable for you:</strong> ${v.suitable_items.map((i) => `${esc(i.name)} (${inr(i.price)})`).join(', ')}</div>` : '<div class="small muted">The restaurant has not published its menu yet.</div>'}
    <div class="row" style="margin-top:14px"><button class="btn soft sm" data-menu="${esc(v.id)}">View menu</button>
      <button class="btn terra sm" data-book="${esc(v.id)}">Book a table</button></div>
  </article>`;
}

export async function showMenu(venueId, filters = {}) {
  const m = openModal('Loading\u2026', '<div class="skeleton"></div>');
  try {
    const v = await api(`/api/venues/${venueId}`, { params: filters });
    $('h3', m.el).textContent = v.name;
    $('.modal-b', m.el).innerHTML = `
      <p class="muted" style="margin-top:-6px">${esc(prettyArea(v.area))} &middot; ${esc(cap(v.type))} &middot; ${esc(v.open)}\u2013${esc(v.close)}${v.closed_days.length ? ' &middot; closed ' + esc(v.closed_days.join(', ')) : ''}</p>
      <div class="chips" style="margin-bottom:12px">${labelChips(v.labels) || '<span class="small muted">No sustainability evidence recorded</span>'}</div>
      ${v.menu.length ? '' : '<div class="notice info">This restaurant has not published its menu yet.</div>'}<div class="table-wrap"${v.menu.length ? '' : ' hidden'}><table class="t"><thead><tr><th>Dish</th><th>Diet</th><th>Spice</th><th>Price</th><th>Fits you?</th></tr></thead><tbody>
      ${v.menu.map((i) => `<tr><td><strong>${esc(i.name)}</strong>${i.allergens.length ? `<div class="small muted">Contains: ${esc(i.allergens.join(', '))}</div>` : ''}</td>
        <td><span class="chip ${dietClass(i.diet)}">${dietLabel(i.diet)}</span></td><td>${spice(i.spice)}</td><td>${inr(i.price)}</td>
        <td>${i.fits_profile ? '<span class="chip green">Yes</span>' : `<span class="chip terra" title="${esc(i.why_not.join(' '))}">No</span>`}</td></tr>`).join('')}
      </tbody></table></div>
      <div class="notice info" style="margin-top:14px">${v.address ? `\uD83D\uDCCD ${esc(v.address)}${v.phone ? ' &middot; \uD83D\uDCDE ' + esc(v.phone) : ''}<br>` : ''}${esc(v.disclaimer)} For allergies, always confirm ingredients and cross-contamination with the restaurant.</div>
      <div class="row" style="margin-top:14px"><button class="btn terra" data-book-in-modal="${esc(v.id)}">Book a table</button></div>`;
    const b = $('[data-book-in-modal]', m.el);
    if (b) b.addEventListener('click', () => { m.close(); showBooking({ venue_id: v.id, venue_name: v.name }); });
  } catch (e) { m.close(); toast(e.message, 'err'); }
}

// ---------- booking ----------
const TIMES = [];
for (let h = 8; h <= 22; h++) for (const mm of ['00', '30']) TIMES.push(`${String(h).padStart(2, '0')}:${mm}`);

export function showBooking({ venue_id = '', venue_name = '', date, time, party = 2 }) {
  if (!auth.token) { toast('Please sign in to book a table.', 'err'); location.hash = '#/login?next=' + encodeURIComponent(location.hash.slice(1)); return; }
  if (auth.user.role !== 'tourist') { toast('Booking requests are for visitor accounts.', 'err'); return; }
  const key = uid();
  const t = time && TIMES.includes(time) ? time : '19:30';
  const m = openModal('Book a table', `
    <div class="field"><label class="f" for="b-venue">Restaurant</label><select class="inp" id="b-venue"><option value="">Loading restaurants\u2026</option></select><div class="small muted" id="b-venue-info" style="margin-top:4px"></div></div>
    <div class="grid2"><div class="field"><label class="f" for="b-date">Date</label><input class="inp" id="b-date" type="date" min="${todayISO()}" value="${esc(date || '')}"></div>
    <div class="field"><label class="f" for="b-time">Time</label><select class="inp" id="b-time">${TIMES.map((x) => `<option ${x === t ? 'selected' : ''}>${x}</option>`).join('')}</select></div></div>
    <div class="grid2"><div class="field"><label class="f" for="b-party">Guests (1\u201320)</label><input class="inp" id="b-party" type="number" min="1" max="20" value="${party}"></div>
    <div class="field"><label class="f" for="b-phone">Your phone (optional)</label><input class="inp" id="b-phone" type="tel" maxlength="40" placeholder="+91 \u2026"></div></div>
    <div class="field"><label class="f" for="b-email">Email for your booking PDF</label><input class="inp" id="b-email" type="email" maxlength="255" value="${esc(auth.user.email)}"></div>
    <div class="field"><label class="f" for="b-notes">Notes for the restaurant (optional)</label><textarea class="inp" id="b-notes" maxlength="500" placeholder="e.g. window table, one guest is vegan"></textarea></div>
    <div id="b-avail" class="small" style="margin-bottom:10px" aria-live="polite"></div>
    <label class="switch" style="margin-bottom:14px"><input type="checkbox" id="b-confirm"> <span>I confirm these details. The restaurant will accept or decline, and a PDF is emailed to me.</span></label>
    <div class="row"><button class="btn ghost" id="b-check">Check availability</button><button class="btn terra" id="b-go" disabled>Request booking</button></div>`, { narrow: true });
  const sel = $('#b-venue', m.el), info = $('#b-venue-info', m.el);
  const showInfo = () => { const o = sel.selectedOptions[0]; info.textContent = o && o.dataset.addr ? `\uD83D\uDCCD ${o.dataset.addr}` : ''; };
  api('/api/venues/options').then((list) => {
    if (!list.length) { sel.innerHTML = '<option value="">No restaurants have registered yet</option>'; return; }
    const byArea = {};
    list.forEach((v) => { (byArea[v.area] = byArea[v.area] || []).push(v); });
    sel.innerHTML = '<option value="">Choose a restaurant\u2026</option>' + Object.keys(byArea).sort().map((a) => `<optgroup label="${esc(prettyArea(a))}">${byArea[a].map((v) => `<option value="${esc(v.id)}" data-addr="${esc(v.address)}" ${v.accepting_bookings ? '' : 'disabled'}>${esc(v.name)} (${esc(cap(v.type))})${v.accepting_bookings ? '' : ' \u2013 not taking bookings'}</option>`).join('')}</optgroup>`).join('');
    if (venue_id) sel.value = venue_id; showInfo();
  }).catch((e) => { sel.innerHTML = `<option value="">${esc(e.message)}</option>`; });
  sel.addEventListener('change', showInfo);
  const val = () => ({ venue_id: sel.value, date: $('#b-date', m.el).value, time: $('#b-time', m.el).value, party_size: Number($('#b-party', m.el).value),
    notes: $('#b-notes', m.el).value, contact_email: $('#b-email', m.el).value.trim(), contact_phone: $('#b-phone', m.el).value.trim() });
  const go = $('#b-go', m.el);
  $('#b-confirm', m.el).addEventListener('change', (e) => { go.disabled = !e.target.checked; });
  $('#b-check', m.el).addEventListener('click', async () => {
    const v = val(); const box = $('#b-avail', m.el);
    if (!v.venue_id) { box.innerHTML = '<span class="chip terra">Choose a restaurant first</span>'; return; }
    if (!v.date) { box.innerHTML = '<span class="chip terra">Choose a date first</span>'; return; }
    try {
      const r = await api('/api/availability', { params: { venue_id: v.venue_id, date: v.date, time: v.time, party_size: v.party_size } });
      box.innerHTML = r.available ? `<span class="chip green">Available</span> about ${r.seats_left_after} seats would remain.` : `<span class="chip terra">Not available</span> ${esc(r.reason)}`;
    } catch (e) { box.textContent = e.message; }
  });
  go.addEventListener('click', async () => {
    const v = val();
    if (!v.venue_id) { toast('Please choose a restaurant.', 'err'); return; }
    if (!v.date) { toast('Please choose a date.', 'err'); return; }
    go.disabled = true; go.textContent = 'Requesting\u2026';
    try {
      const r = await api('/api/bookings', { method: 'POST', body: { ...v, confirm: true, idempotency_key: key } });
      m.close();
      showBookingResult(r.booking, r.created, r.message);
    } catch (e) { toast(e.message, 'err'); go.disabled = false; go.textContent = 'Request booking'; }
  });
}

export function showBookingResult(b, created = true, message = '') {
  openModal(created ? 'Booking requested' : 'Booking already exists', `
    <div class="notice ok"><strong>${esc(b.reference)}</strong> &middot; <span class="status ${esc(b.status)}">${esc(b.status)}</span></div>
    <ul class="clean" style="margin-top:12px"><li><strong>Restaurant:</strong> ${esc(b.venue_name)}</li><li><strong>When:</strong> ${esc(b.date)} at ${esc(b.time)}</li><li><strong>Guests:</strong> ${b.party_size}</li></ul>
    <p class="small muted" style="margin-top:12px">${esc(message)} The booking stays <em>pending</em> until the restaurant accepts it. Check <a href="#/bookings">My bookings</a> for the status, the PDF and the email status.</p>
    <div class="row"><a class="btn" href="#/bookings" data-close>View my bookings</a></div>`, { narrow: true,
    onMount: (el, close) => $$('[data-close]', el).forEach((a) => a.addEventListener('click', close)) });
}

// ---------- itinerary ----------
export function planView(plan, { actions = true } = {}) {
  const ver = plan.verification;
  const days = plan.days;
  return `<div data-plan-root>
    <div class="row" style="justify-content:space-between;margin-bottom:6px"><div><h2 style="margin:0">${esc(plan.title)}</h2>
      <div class="muted small">${esc(plan.profile_summary)} &middot; travelling by ${esc(plan.transport)}</div></div>
      <span class="chip ${ver.verdict === 'PASS' ? 'green' : 'terra'}" title="Independent check against registered venues, your diet, hours and budget">Verifier: ${esc(ver.verdict)}</span></div>
    <div class="kpis" style="margin:14px 0"><div class="kpi"><b>${plan.days_count}</b><span>days</span></div><div class="kpi"><b>${inr(plan.totals.est_food_cost_per_person)}</b><span>est. food cost / person</span></div>
      <div class="kpi"><b>${Math.round(plan.totals.travel_minutes / plan.days_count)}</b><span>avg. travel min / day</span></div></div>
    ${plan.assumptions.map((a) => `<div class="notice info" style="margin-bottom:8px">${esc(a)}</div>`).join('')}
    ${plan.warnings.map((w) => `<div class="notice warn" style="margin-bottom:8px">${esc(w)}</div>`).join('')}
    <div class="daytabs" role="tablist">${days.map((d, i) => `<button role="tab" class="${i === 0 ? 'on' : ''}" data-day="${i}">Day ${d.day}${d.weekday ? ' \u00B7 ' + esc(d.weekday.slice(0, 3)) : ''}</button>`).join('')}</div>
    ${days.map((d, i) => `<section class="${i === 0 ? '' : 'hidden'}" data-day-panel="${i}">
      <h3>${esc(d.theme)}</h3>
      ${d.highlights.length ? `<p class="small muted">\uD83E\uDDED Worth seeing: ${d.highlights.slice(0, 3).map(esc).join(' &middot; ')}</p>` : ''}
      <div class="timeline">${d.stops.map((s) => `
        ${s.travel.minutes ? `<div class="travel">\u2193 about ${s.travel.minutes} min by ${esc(s.travel.mode)}</div>` : ''}
        <div class="stop card flat"><div class="meal">${mealIcon(s.meal)} ${esc(s.meal)} &middot; ${esc(s.time)}</div>
          <h4 style="margin:4px 0">${esc(s.venue.name)}</h4>
          <div class="small muted">${esc(prettyArea(s.venue.area))} &middot; ${esc(cap(s.venue.type))}</div>
          <ul class="clean" style="margin:8px 0">${s.items.map((i) => `<li>${esc(i.name)} <span class="chip ${dietClass(i.diet)}">${dietLabel(i.diet)}</span> <span class="muted small">${inr(i.price)}</span></li>`).join('')}</ul>
          <div class="chips">${s.labels.map((l) => `<span class="chip green"><span class="leaf" style="margin:0"></span>${esc(l)}</span>`).join('')}</div>
          <div class="row" style="margin-top:10px;justify-content:space-between"><strong>${inr(s.est_cost)} <span class="muted small" style="font-weight:400">per person</span></strong>
          ${actions ? `<button class="btn ghost sm" data-plan-book="${esc(s.venue.id)}" data-name="${esc(s.venue.name)}" data-time="${esc(s.time)}" data-date="${esc(d.date || '')}">Book a table</button>` : ''}</div></div>`).join('')}
        ${d.unfilled.map((m) => `<div class="notice warn">No registered restaurant matched ${esc(m)} for your constraints.</div>`).join('')}
        ${(d.live_suggestions || []).map((ls) => `<div class="card flat"><div class="meal">${mealIcon(ls.meal)} ${esc(ls.meal)} &middot; live from Google</div>${ls.places.map((p) => `<div class="small" style="margin-top:6px"><strong>${esc(p.name)}</strong>${p.rating ? ` \u2605 ${p.rating}` : ''}<div class="muted">${esc(p.address || '')}${p.phone ? ' &middot; ' + esc(p.phone) : ''} ${p.maps_url ? `<a href="${esc(p.maps_url)}" target="_blank" rel="noopener noreferrer">map</a>` : ''}</div></div>`).join('')}<div class="small muted" style="margin-top:6px">Real places, not bookable here. Hours not verified.</div></div>`).join('')}</div>
      <p class="small muted">Day total about ${inr(d.est_food_cost)} &middot; ${d.travel_minutes} min of travel</p></section>`).join('')}
    <p class="small muted" style="margin-top:18px">${esc(plan.disclaimer)}</p></div>`;
}

export function wirePlan(root, plan, hooks = {}) {
  $$('[data-day]', root).forEach((b) => b.addEventListener('click', () => {
    $$('[data-day]', root).forEach((x) => x.classList.toggle('on', x === b));
    $$('[data-day-panel]', root).forEach((p) => p.classList.toggle('hidden', p.dataset.dayPanel !== b.dataset.day));
  }));
  $$('[data-plan-book]', root).forEach((b) => b.addEventListener('click', () => showBooking({ venue_id: b.dataset.planBook, venue_name: b.dataset.name, time: b.dataset.time, date: b.dataset.date })));
}

export async function savePlan(plan) {
  if (!auth.token) { toast('Sign in to save trips.', 'err'); location.hash = '#/login?next=%2Fplanner'; return; }
  try { const r = await api('/api/itineraries', { method: 'POST', body: { plan } }); toast(r.message, 'ok'); } catch (e) { toast(e.message, 'err'); }
}

export async function emailPlan(plan) {
  if (!auth.token) { toast('Sign in to email your plan.', 'err'); return; }
  try {
    const r = await api('/api/itinerary/email', { method: 'POST', body: { plan } });
    toast(r.message, 'ok');
  } catch (e) { toast(e.message, 'err'); }
}
