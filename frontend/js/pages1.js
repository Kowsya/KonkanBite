// Pages: home, discover, planner.
import { api, auth, getAreas } from './api.js';
import { $, $$, esc, toast, inr, cap, debounce, prettyArea, todayISO } from './util.js';
import { dishCard, venueCard, showRecipe, showMenu, showBooking, planView, wirePlan, savePlan, emailPlan, labelChips } from './components.js';

const HERO_ART = `<svg class="hero-art" viewBox="0 0 1440 170" preserveAspectRatio="none" aria-hidden="true" height="150">
  <path d="M0 90 C240 30 420 130 720 80 C1000 30 1200 120 1440 70 L1440 170 L0 170Z" fill="#fbf6ea" opacity=".14"/>
  <path d="M0 115 C260 60 460 150 740 105 C1020 60 1220 140 1440 100 L1440 170 L0 170Z" fill="#fbf6ea" opacity=".28"/>
  <path d="M0 140 C300 100 500 165 780 135 C1060 105 1250 160 1440 130 L1440 170 L0 170Z" fill="#fbf6ea"/></svg>
  <svg style="position:absolute;left:3%;bottom:70px;opacity:.28" width="170" height="220" viewBox="0 0 170 220" aria-hidden="true" fill="none" stroke="#fbf6ea" stroke-width="5" stroke-linecap="round">
  <path d="M90 215 C92 160 82 110 96 60"/><path d="M96 60 C70 40 40 48 20 70"/><path d="M96 60 C80 30 60 20 34 24"/><path d="M96 60 C120 34 150 36 166 56"/><path d="M96 60 C112 28 132 16 156 18"/><path d="M96 60 C100 36 100 20 94 4"/></svg>`;

export const Logo = `<svg width="34" height="34" viewBox="0 0 40 40" aria-hidden="true"><circle cx="20" cy="20" r="19" fill="#0f5c4d"/><circle cx="20" cy="22" r="10" fill="#fbf6ea"/><circle cx="20" cy="22" r="6.5" fill="#e0a33b"/><path d="M20 12 C14 6 8 7 5 11 C10 9 15 11 20 12Z" fill="#6fcf97"/><path d="M20 12 C26 6 32 7 35 11 C30 9 25 11 20 12Z" fill="#6fcf97"/></svg>`;

export async function home(root) {
  const [dishes, venues] = await Promise.all([api('/api/dishes', { params: { category: 'main' } }), api('/api/venues', { params: { sustainable: true } })]);
  const picks = ['xit-kodi', 'khatkhate', 'chicken-xacuti'].map((id) => dishes.dishes.find((d) => d.id === id)).filter(Boolean);
  root.innerHTML = `
  <section class="hero"><div class="hero-sun"></div><div class="wrap" style="position:relative;z-index:2">
    <span class="eyebrow">Personalised &middot; Sustainable &middot; Goan</span>
    <h1>Discover Goa, one plate at a time.</h1>
    <p class="lead">KonkanBite is your AI food companion for the Konkan coast: dishes that fit your diet, multi-day food journeys and real table bookings with a PDF confirmation in your inbox, with a memory that welcomes you back.</p>
    <form class="askbox" id="ask" role="search"><input id="ask-in" aria-label="Ask KonkanBite" placeholder="Try: I have prawns, coconut and tamarind\u2026" maxlength="300"><button class="btn terra" type="submit">Ask</button></form>
    <div class="quick">${['What goes into xacuti?', 'Plan 3 days in Panjim, vegetarian', 'Sustainable lunch near Panjim', 'I have mushrooms, coconut and red chillies'].map((q) => `<button data-q="${esc(q)}">${esc(q)}</button>`).join('')}</div>
    <div class="stats"><div><b>${dishes.count}</b><span>Goan dishes with full recipes</span></div><div><b>${venues.count}</b><span>venues with sustainability evidence</span></div><div><b>6</b><span>specialist AI agents</span></div></div>
  </div>${HERO_ART}</section>

  <section class="section"><div class="wrap"><div class="section-head"><span class="eyebrow">What you can do</span><h2>Three ways to taste Goa</h2><p>Each one works from a Goan recipe database and live Google data for real places, so answers are grounded rather than invented.</p></div>
    <div class="grid g3">
      <a class="card hover" href="#/discover?tab=cook" style="color:inherit;text-decoration:none"><div class="badge-ico">\uD83E\uDD65</div><h3 style="margin-top:12px">Cook from what you have</h3><p class="small muted">List your ingredients and get Goan dishes you can make, what is missing, and simple substitutes.</p><span class="chip green">Module 1</span></a>
      <a class="card hover" href="#/discover?tab=dishes" style="color:inherit;text-decoration:none"><div class="badge-ico" style="background:var(--terra-3)">\uD83C\uDF5B</div><h3 style="margin-top:12px">Know every dish</h3><p class="small muted">Name a dish and see its ingredients with quantities, masala, origin, steps and allergens.</p><span class="chip terra">Module 2</span></a>
      <a class="card hover" href="#/planner" style="color:inherit;text-decoration:none"><div class="badge-ico" style="background:var(--blue-3)">\uD83D\uDDFA\uFE0F</div><h3 style="margin-top:12px">Plan your food journey</h3><p class="small muted">Breakfast to dinner across one to seven days, clustered by area with travel time, diet and budget respected.</p><span class="chip blue">Module 3</span></a>
    </div></div></section>

  <section class="section alt"><div class="wrap"><div class="section-head"><span class="eyebrow">How it works</span><h2>An AI team, not a single chatbot</h2></div>
    <div class="steps"><div class="card"><h4>You ask</h4><p class="small muted">Chat in plain language. Diet, spice, budget and allergies are treated as hard rules.</p></div>
    <div class="card"><h4>Specialists work</h4><p class="small muted">An orchestrator delegates to recipe, diet and sustainability, venue scout, itinerary and booking agents.</p></div>
    <div class="card"><h4>A verifier checks</h4><p class="small muted">Every plan is re-checked against registered venues, opening hours, your diet and budget before you see it.</p></div>
    <div class="card"><h4>You stay in control</h4><p class="small muted">Bookings need your explicit confirmation. Memory is saved only with your consent and can be erased.</p></div></div></div></section>

  <section class="section"><div class="wrap"><div class="row" style="justify-content:space-between;align-items:flex-end"><div class="section-head" style="margin:0"><span class="eyebrow">Start here</span><h2>Classic Goan plates</h2></div><a class="btn ghost" href="#/discover">Explore all dishes</a></div>
    <div class="grid g3" style="margin-top:24px">${picks.map(dishCard).join('')}</div></div></section>

  <section class="section alt"><div class="wrap"><div class="section-head"><span class="eyebrow">Sustainability, with evidence</span><h2>No green-washing</h2>
    <p>A sustainability label only appears when there is a recorded evidence entry behind it. If there is none, KonkanBite says so.</p></div>
    <div class="grid g3">${venues.venues.slice(0, 3).map((v) => `<div class="card flat"><h4>${esc(v.name)}</h4><div class="small muted" style="margin-bottom:10px">${esc(prettyArea(v.area))} &middot; registered restaurant</div><div class="chips">${labelChips(v.labels)}</div></div>`).join('')}</div></div></section>`;
  const go = (q) => { sessionStorage.setItem('kb_prefill', q); location.hash = auth.token ? '#/chat' : '#/login?next=%2Fchat'; };
  $('#ask', root).addEventListener('submit', (e) => { e.preventDefault(); const v = $('#ask-in', root).value.trim(); if (v) go(v); });
  $$('.quick button', root).forEach((b) => b.addEventListener('click', () => go(b.dataset.q)));
  wireCards(root, {});
}

export function wireCards(root, ctx) {
  // <main> is reused by every page, so remove handlers from the previous render before adding new ones.
  if (root._kb) { root.removeEventListener('click', root._kb.click); root.removeEventListener('keydown', root._kb.key); }
  const click = async (e) => {
    const t = e.target.closest('[data-dish],[data-menu],[data-book],[data-fav]');
    if (!t || !root.contains(t)) return;
    if (t.dataset.fav) {
      e.stopPropagation();
      if (!auth.token) { toast('Sign in to save favourites.', 'err'); return; }
      const id = t.dataset.fav; const favs = ctx.favs || (ctx.favs = new Set());
      try {
        if (favs.has(id)) { await api(`/api/favorites/${id}`, { method: 'DELETE' }); favs.delete(id); t.textContent = '\u2661'; t.removeAttribute('style'); toast('Removed from favourites'); }
        else { await api('/api/favorites', { method: 'POST', body: { venue_id: id } }); favs.add(id); t.textContent = '\u2665'; t.style.cssText = 'background:var(--terra-3);color:var(--terra)'; toast('Saved to favourites', 'ok'); }
      } catch (err) { toast(err.message, 'err'); }
      return;
    }
    if (t.dataset.menu) return showMenu(t.dataset.menu, ctx.filters ? ctx.filters() : {});
    if (t.dataset.book) { const v = t.closest('[data-venue]'); return showBooking({ venue_id: t.dataset.book, venue_name: v ? $('h3', v).textContent : t.dataset.book }); }
    if (t.dataset.dish) return showRecipe(t.dataset.dish);
  };
  const key = (e) => { const c = e.target.closest('[data-dish]'); if (c && (e.key === 'Enter' || e.key === ' ')) { e.preventDefault(); showRecipe(c.dataset.dish); } };
  root._kb = { click, key };
  root.addEventListener('click', click);
  root.addEventListener('keydown', key);
}

// ---------------- Discover ----------------
export async function discover(root, query) {
  const areas = await getAreas();
  const ctx = { favs: new Set() };
  if (auth.token && auth.user.role === 'tourist') { try { ctx.favs = new Set((await api('/api/memory')).favorites.map((f) => f.venue_id)); } catch { /* ignore */ } }
  let tab = ['dishes', 'venues', 'live', 'cook'].includes(query.get('tab')) ? query.get('tab') : 'dishes';
  root.innerHTML = `<div class="wrap page"><div class="page-head"><span class="eyebrow">Discover</span><h1 style="font-size:2.4rem">Goan food and where to find it</h1>
    <p>Filters apply your diet, spice limit, exclusions and allergies. Restaurants shown are registered by their owners and can be booked; the Live Goa tab shows real places from Google.</p></div>
    <div class="tabs" role="tablist"><button data-tab="dishes">Dishes &amp; recipes</button><button data-tab="venues">Restaurants</button><button data-tab="live">Live Goa places</button><button data-tab="cook">Cook from ingredients</button></div>
    <div id="d-body"></div></div>`;
  const body = $('#d-body', root);
  const filterHtml = (venues) => `<form class="filters" id="flt"><div><label class="f" for="f-q">Search</label><input class="inp" id="f-q" placeholder="${venues ? 'name, cuisine\u2026' : 'dish, ingredient\u2026'}"></div>
    <div><label class="f" for="f-diet">Diet</label><select class="inp" id="f-diet"><option value="none">Any</option><option value="vegan">Vegan</option><option value="vegetarian">Vegetarian</option><option value="eggetarian">Vegetarian + egg</option><option value="pescatarian">Pescatarian</option></select></div>
    <div><label class="f" for="f-spice">Max spice: <span id="f-sv">5</span>/5</label><input type="range" id="f-spice" min="1" max="5" value="5"></div>
    <div><label class="f" for="f-ex">Exclude ingredients</label><input class="inp" id="f-ex" placeholder="e.g. mushroom, onion"></div>
    <div><label class="f" for="f-al">Allergies</label><input class="inp" id="f-al" placeholder="e.g. cashew, egg"></div>
    ${venues ? `<div><label class="f" for="f-area">Area</label><select class="inp" id="f-area"><option value="">All Goa</option>${areas.map((a) => `<option value="${a.id}">${esc(a.name)}</option>`).join('')}</select></div>
    <div><label class="f" for="f-meal">Meal</label><select class="inp" id="f-meal"><option value="">Any</option><option>breakfast</option><option>lunch</option><option>snack</option><option>dinner</option></select></div>
    <div><label class="switch"><input type="checkbox" id="f-sus"> <span>Only with sustainability evidence</span></label></div>` : `<div><label class="f" for="f-cat">Category</label><select class="inp" id="f-cat"><option value="">All</option><option value="main">Main</option><option value="side">Side</option><option value="breakfast">Breakfast</option><option value="dessert">Dessert</option><option value="drink">Drink</option></select></div>`}</form>`;
  const vals = () => ({ q: $('#f-q', root)?.value.trim() || '', diet: $('#f-diet', root).value, spice_max: $('#f-spice', root).value, exclude: $('#f-ex', root).value, allergies: $('#f-al', root).value });
  ctx.filters = () => { const v = vals(); return { diet: v.diet, spice_max: v.spice_max, exclude: v.exclude, allergies: v.allergies }; };

  async function load() {
    const list = $('#d-list', root); list.innerHTML = '<div class="grid g3">' + '<div class="skeleton"></div>'.repeat(3) + '</div>';
    try {
      if (tab === 'dishes') {
        const r = await api('/api/dishes', { params: { ...vals(), category: $('#f-cat', root).value } });
        list.innerHTML = r.count ? `<p class="muted small">${r.count} dishes</p><div class="grid g3">${r.dishes.map(dishCard).join('')}</div>` : '<div class="empty"><div class="big">\uD83E\uDD65</div>No dishes match those filters. Try relaxing the spice limit or exclusions.</div>';
      } else {
        const r = await api('/api/venues', { params: { ...vals(), area: $('#f-area', root).value, meal: $('#f-meal', root).value, sustainable: $('#f-sus', root).checked } });
        list.innerHTML = r.count ? `<p class="muted small">${r.count} registered restaurant${r.count > 1 ? 's' : ''}</p><div class="grid g2">${r.venues.map((v) => venueCard(v, ctx.favs)).join('')}</div>` : '<div class="empty"><div class="big">\uD83C\uDF7D\uFE0F</div>No registered restaurant matches yet. Restaurant owners can add theirs on the owner website; meanwhile try <a href="#/discover?tab=live">Live Goa places</a>.</div>';
      }
    } catch (e) { list.innerHTML = `<div class="notice bad">${esc(e.message)}</div>`; }
  }
  function render() {
    $$('.tabs [data-tab]', root).forEach((b) => b.classList.toggle('on', b.dataset.tab === tab));
    if (tab === 'cook') { renderCook(body); return; }
    if (tab === 'live') { renderLive(body, areas); return; }
    body.innerHTML = filterHtml(tab === 'venues') + '<div id="d-list"></div>';
    $('#f-spice', root).addEventListener('input', (e) => { $('#f-sv', root).textContent = e.target.value; });
    $('#flt', root).addEventListener('input', debounce(load, 300));
    $('#flt', root).addEventListener('submit', (e) => e.preventDefault());
    load();
  }
  $$('.tabs [data-tab]', root).forEach((b) => b.addEventListener('click', () => { tab = b.dataset.tab; render(); }));
  wireCards(root, ctx);
  render();
}

function webRecipes(r) {
  if (r.web && r.web.length) return `<h3 style="margin:26px 0 10px">Real Goan recipes online <span class="chip blue">Google via Serper</span></h3><div class="stack">${r.web.map((w) => `<a class="card flat" href="${esc(w.link)}" target="_blank" rel="noopener noreferrer" style="color:inherit;text-decoration:none"><strong>${esc(w.title)}</strong><div class="small muted">${esc(w.site)}</div><p class="small" style="margin:6px 0 0">${esc(w.snippet)}</p></a>`).join('')}</div>`;
  return r.web_error ? `<div class="notice warn" style="margin-top:18px">${esc(r.web_error)}</div>` : '';
}

function renderLive(body, areas) {
  body.innerHTML = `<form class="filters" id="lv"><div><label class="f" for="l-area">Area</label><select class="inp" id="l-area"><option value="">All Goa</option>${areas.map((a) => `<option value="${a.id}">${esc(a.name)}</option>`).join('')}</select></div>
    <div><label class="f" for="l-kind">Looking for</label><select class="inp" id="l-kind"><option value="restaurants">Restaurants</option><option value="cafes">Cafes</option><option value="beach shacks">Beach shacks</option><option value="bakeries">Bakeries</option><option value="thali houses">Thali houses</option><option value="seafood restaurants">Seafood</option></select></div>
    <div><label class="f" for="l-diet">Diet</label><select class="inp" id="l-diet"><option value="none">Any</option><option value="vegetarian">Vegetarian</option><option value="vegan">Vegan</option></select></div>
    <div><label class="f" for="l-q">Or search by name</label><input class="inp" id="l-q" placeholder="e.g. fish thali"></div></form><div id="l-list"></div>`;
  const list = $('#l-list', body);
  async function load() {
    list.innerHTML = '<div class="grid g3">' + '<div class="skeleton"></div>'.repeat(3) + '</div>';
    try {
      const r = await api('/api/places/live', { params: { area: $('#l-area', body).value, kind: $('#l-kind', body).value, diet: $('#l-diet', body).value, q: $('#l-q', body).value.trim() } });
      if (r.error) { list.innerHTML = `<div class="notice warn">${esc(r.error)}</div>`; return; }
      list.innerHTML = r.places.length ? `<p class="muted small">${r.places.length} real places in Goa from Google. Hours are not verified. To book, the restaurant must be registered on KonkanBite.</p><div class="grid g2">${r.places.map((p) => `<article class="card"><h3 style="margin:0">${esc(p.name)}</h3><div class="muted small">${esc(p.category || '')}${p.rating ? ` &middot; \u2605 ${p.rating}${p.rating_count ? ' (' + p.rating_count + ')' : ''}` : ''}</div>
        <p class="small" style="margin:10px 0">\uD83D\uDCCD ${esc(p.address)}${p.phone ? `<br>\uD83D\uDCDE ${esc(p.phone)}` : ''}</p><div class="row"><a class="btn soft sm" href="${esc(p.maps_url)}" target="_blank" rel="noopener noreferrer">Open in Maps</a>${p.website ? `<a class="btn ghost sm" href="${esc(p.website)}" target="_blank" rel="noopener noreferrer">Website</a>` : ''}${p.registered ? '<span class="chip green">Bookable on KonkanBite</span>' : ''}</div></article>`).join('')}</div>` : '<div class="empty"><div class="big">\uD83D\uDD0D</div>No places found for that search.</div>';
    } catch (e) { list.innerHTML = `<div class="notice bad">${esc(e.message)}</div>`; }
  }
  $('#lv', body).addEventListener('input', debounce(load, 450));
  $('#lv', body).addEventListener('submit', (e) => e.preventDefault());
  load();
}

export async function book(root) {
  const [areas, list] = await Promise.all([getAreas(), api('/api/venues/options')]);
  const areaIds = [...new Set(list.map((v) => v.area))];
  root.innerHTML = `<div class="wrap page"><div class="page-head"><span class="eyebrow">Book a table</span><h1 style="font-size:2.4rem">Restaurants you can book</h1>
    <p>Every restaurant, cafe and local place registered by its owner on KonkanBite. The owner accepts or declines your request, and a PDF with the details is emailed to you.</p></div>
    ${list.length ? `<form class="filters" id="bf"><div><label class="f" for="bk-q">Search</label><input class="inp" id="bk-q" placeholder="name or place type"></div>
      <div><label class="f" for="bk-area">Area</label><select class="inp" id="bk-area"><option value="">All areas</option>${areaIds.map((a) => `<option value="${a}">${esc(prettyArea(a))}</option>`).join('')}</select></div></form><div id="bk-list"></div>`
      : '<div class="empty"><div class="big">\uD83C\uDF7D\uFE0F</div>No restaurants have registered yet. Restaurant owners can register on the owner website. Meanwhile, browse real places on <a href="#/discover?tab=live">Live Goa places</a>.</div>'}</div>`;
  if (!list.length) return;
  const draw = () => {
    const q = $('#bk-q', root).value.trim().toLowerCase(), a = $('#bk-area', root).value;
    const rows = list.filter((v) => (!a || v.area === a) && (!q || `${v.name} ${v.type} ${v.address}`.toLowerCase().includes(q)));
    $('#bk-list', root).innerHTML = rows.length ? `<p class="muted small">${rows.length} restaurant${rows.length > 1 ? 's' : ''}</p><div class="grid g2">${rows.map((v) => `<article class="card"><div class="row" style="justify-content:space-between"><h3 style="margin:0">${esc(v.name)}</h3><span class="chip">${esc(cap(v.type))}</span></div>
      <div class="muted small">${esc(prettyArea(v.area))} &middot; ${esc(v.open)}\u2013${esc(v.close)}${v.closed_days.length ? ' &middot; closed ' + esc(v.closed_days.join(', ')) : ''}</div>${v.address ? `<p class="small" style="margin:8px 0">\uD83D\uDCCD ${esc(v.address)}</p>` : ''}
      <div class="row" style="margin-top:12px"><button class="btn soft sm" data-menu="${esc(v.id)}">View menu</button>${v.accepting_bookings ? `<button class="btn terra sm" data-book="${esc(v.id)}">Book a table</button>` : '<span class="chip">Not taking bookings</span>'}</div></article>`).join('')}</div>` : '<div class="empty">No restaurant matches that search.</div>';
  };
  $('#bf', root).addEventListener('input', draw); $('#bf', root).addEventListener('submit', (e) => e.preventDefault());
  draw();
  wireCards(root, { filters: () => ({}) });
}

function renderCook(body) {
  body.innerHTML = `<div class="split"><div class="card sticky"><h3>What is in your kitchen?</h3><p class="small muted">Separate ingredients with commas.</p>
    <form id="cook-f"><div class="field"><textarea class="inp" id="c-in" maxlength="400" placeholder="prawns, coconut, tamarind, red chillies"></textarea></div>
    <div class="field"><label class="f" for="c-diet">Diet</label><select class="inp" id="c-diet"><option value="none">Any</option><option value="vegan">Vegan</option><option value="vegetarian">Vegetarian</option><option value="pescatarian">Pescatarian</option></select></div>
    <button class="btn" style="width:100%">Find Goan dishes</button></form></div><div id="c-out"><div class="empty"><div class="big">\uD83C\uDF72</div>Tell me what you have and I will suggest Goan dishes you can cook.</div></div></div>`;
  $('#cook-f', body).addEventListener('submit', async (e) => {
    e.preventDefault();
    const ingredients = $('#c-in', body).value.split(/,|;|\band\b|\n/i).map((s) => s.trim()).filter(Boolean);
    if (!ingredients.length) { toast('Add at least one ingredient.', 'err'); return; }
    const out = $('#c-out', body); out.innerHTML = '<div class="skeleton"></div>';
    try {
      const r = await api('/api/dishes/by-ingredients', { method: 'POST', body: { ingredients, profile: { diet: $('#c-diet', body).value } } });
      out.innerHTML = r.matches.length ? `<div class="stack">${r.matches.map((m) => `<article class="card hover" data-dish="${esc(m.dish_id)}" tabindex="0" role="button">
        <div class="row" style="justify-content:space-between"><h3 style="margin:0">${esc(m.name)}</h3><span class="chip green">${m.you_have.length} of ${m.you_have.length + m.missing.length} ingredients</span></div>
        <p class="small muted">${esc(m.description)}</p><p class="small"><strong>You have:</strong> ${m.you_have.map(esc).join(', ') || '\u2013'}</p>
        <p class="small"><strong>Still needed:</strong> ${m.missing.map(esc).join(', ') || 'nothing else'}</p><span class="small" style="color:var(--green)">Open full recipe \u2192</span></article>`).join('')}</div>`
        : '<div class="empty"><div class="big">\uD83E\uDD14</div>No close match in the Goan recipe database. Real recipes from the web are listed below when available.</div>';
      out.innerHTML += webRecipes(r);
    } catch (err) { out.innerHTML = `<div class="notice bad">${esc(err.message)}</div>`; }
  });
}

// ---------------- Planner ----------------
export async function planner(root) {
  const areas = await getAreas();
  let saved = null;
  if (auth.token && auth.user.role === 'tourist') { try { const p = await api('/api/profile'); if (p.saved) saved = p.profile; } catch { /* ignore */ } }
  const p = saved || {};
  root.innerHTML = `<div class="wrap page"><div class="page-head"><span class="eyebrow">Food journey planner</span><h1 style="font-size:2.4rem">Plan breakfast to dinner</h1>
    <p>Stops are clustered by area, checked against opening hours, and filtered by your diet and budget. A verifier re-checks the finished plan.</p></div>
    <div class="split"><form class="card sticky" id="pl-f"><h3>Your trip</h3>
      <div class="grid2"><div class="field"><label class="f" for="p-days">Days</label><input class="inp" id="p-days" type="number" min="1" max="7" value="3"></div>
      <div class="field"><label class="f" for="p-date">Start date (optional)</label><input class="inp" id="p-date" type="date" min="${todayISO()}"></div></div>
      <div class="field"><label class="f" for="p-area">Where are you staying?</label><select class="inp" id="p-area">${areas.map((a) => `<option value="${a.id}" ${a.id === (p.base_area || 'panjim') ? 'selected' : ''}>${esc(a.name)} (${esc(a.region)})</option>`).join('')}</select></div>
      <div class="field"><label class="f" for="p-diet">Diet</label><select class="inp" id="p-diet">${[['none', 'Any'], ['vegetarian', 'Vegetarian'], ['vegan', 'Vegan'], ['eggetarian', 'Vegetarian + egg'], ['pescatarian', 'Pescatarian']].map(([v, l]) => `<option value="${v}" ${v === (p.diet || 'none') ? 'selected' : ''}>${l}</option>`).join('')}</select></div>
      <div class="field"><label class="f" for="p-spice">Max spice: <span id="p-sv">${p.spice_max || 5}</span>/5</label><input type="range" id="p-spice" min="1" max="5" value="${p.spice_max || 5}"></div>
      <div class="field"><label class="f" for="p-budget">Budget per meal (\u20B9, optional)</label><input class="inp" id="p-budget" type="number" min="0" step="50" value="${p.budget_per_meal || ''}" placeholder="e.g. 400"></div>
      <div class="field"><label class="f" for="p-ex">Exclude ingredients</label><input class="inp" id="p-ex" value="${esc((p.exclusions || []).join(', '))}" placeholder="e.g. mushroom"></div>
      <div class="field"><label class="f" for="p-al">Allergies</label><input class="inp" id="p-al" value="${esc((p.allergies || []).join(', '))}" placeholder="e.g. cashew"></div>
      <div class="field"><label class="f" for="p-tr">Getting around</label><select class="inp" id="p-tr"><option value="scooter">Scooter</option><option value="taxi">Taxi</option><option value="bus">Bus</option></select></div>
      <label class="switch field"><input type="checkbox" id="p-sus" ${p.sustainability_priority ? 'checked' : ''}> <span>Prioritise sustainable venues</span></label>
      <label class="switch field"><input type="checkbox" id="p-pro" ${p.protein_priority ? 'checked' : ''}> <span>Prioritise protein-rich dishes</span></label>
      <label class="switch field"><input type="checkbox" id="p-snk" checked> <span>Include an afternoon snack</span></label>
      <button class="btn terra lg" style="width:100%">Build my plan</button></form>
    <div id="pl-out"><div class="empty"><div class="big">\uD83E\uDDED</div>Set up your trip and press <strong>Build my plan</strong>.</div></div></div></div>`;
  $('#p-spice', root).addEventListener('input', (e) => { $('#p-sv', root).textContent = e.target.value; });
  const out = $('#pl-out', root);
  function show(plan) {
    out.innerHTML = planView(plan) + `
      <div class="row" style="margin-top:20px;flex-wrap:wrap">
        <button class="btn" id="pl-save" type="button">Save to my trips</button>
        <button class="btn ghost" id="pl-mail" type="button">Email me this plan</button>
        <button class="btn soft" id="pl-print" type="button">Print</button>
        <button class="btn terra" id="pl-book-request" type="button">Let the agent request my restaurant bookings</button>
      </div>
      <section class="card" id="pl-book-panel" hidden style="margin-top:16px">
        <h3>Request bookings for registered restaurants</h3>
        <p class="small muted">Only restaurants registered on KonkanBite can receive requests. Requests are not confirmed until each restaurant owner responds.</p>
        <form id="pl-book-form">
          <div class="grid2">
            <div class="field"><label class="f" for="pl-book-party">Number of people</label><input class="inp" id="pl-book-party" type="number" min="1" max="20" value="2" required></div>
            <div class="field"><label class="f" for="pl-book-time">Preferred time</label><input class="inp" id="pl-book-time" type="time" value="19:00" required></div>
          </div>
          <label class="switch field"><input type="checkbox" id="pl-book-confirm" required> <span>I confirm that I want to send booking requests for the registered restaurants in this itinerary.</span></label>
          <div class="row" style="flex-wrap:wrap"><button class="btn terra" id="pl-book-submit" type="submit">Send booking requests</button><button class="btn ghost" id="pl-book-cancel" type="button">Cancel</button></div>
        </form>
        <div id="pl-book-result" aria-live="polite" style="margin-top:12px"></div>
      </section>`;
    wirePlan(out, plan);
    $('#pl-save', out).addEventListener('click', () => savePlan(plan));
    $('#pl-mail', out).addEventListener('click', () => emailPlan(plan));
    $('#pl-print', out).addEventListener('click', () => window.print());

    $('#pl-book-request', out).addEventListener('click', () => {
      if (!auth.token || !auth.user || auth.user.role !== 'tourist') {
        toast('Please sign in as a tourist before requesting bookings.', 'err');
        location.hash = '#/login?next=%2Fplanner';
        return;
      }
      const panel = $('#pl-book-panel', out);
      panel.hidden = !panel.hidden;
      if (!panel.hidden) panel.scrollIntoView({ behavior: 'smooth', block: 'nearest' });
    });
    $('#pl-book-cancel', out).addEventListener('click', () => { $('#pl-book-panel', out).hidden = true; });
    $('#pl-book-form', out).addEventListener('submit', async (e) => {
      e.preventDefault();
      if (!$('#pl-book-confirm', out).checked) return;
      const submit = $('#pl-book-submit', out);
      const result = $('#pl-book-result', out);
      submit.disabled = true;
      result.innerHTML = '<div class="skeleton" style="height:80px"></div>';
      try {
        const response = await api('/api/bookings/batch', {
          method: 'POST',
          body: {
            plan,
            party_size: Number($('#pl-book-party', out).value),
            preferred_time: $('#pl-book-time', out).value,
            confirm: true
          }
        });
        const rows = Array.isArray(response.results) ? response.results : [];
        result.innerHTML = rows.length
          ? `<div class="stack">${rows.map((item) => `<div class="notice ${item.status === 'error' || item.status === 'unavailable' ? 'warn' : 'ok'}"><strong>${esc(item.venue_name || item.name || 'Restaurant')}</strong><div>${esc(item.message || item.reason || item.status || 'Request submitted')}</div>${item.reference ? `<div class="small">Reference: ${esc(item.reference)}</div>` : ''}</div>`).join('')}</div><p class="small muted">These are booking requests, not confirmed reservations. Check My bookings for updates.</p>`
          : `<div class="notice">${esc(response.message || 'The server did not return individual booking results.')}</div>`;
      } catch (err) {
        result.innerHTML = `<div class="notice bad">${esc(err.message)}<p class="small">If the server says this endpoint is not found, the backend batch-booking endpoint still needs to be added.</p></div>`;
      } finally {
        submit.disabled = false;
      }
    });
    out.scrollIntoView({ behavior: 'smooth', block: 'start' });
  }
  const pending = sessionStorage.getItem('kb_open_plan');
  if (pending) { sessionStorage.removeItem('kb_open_plan'); try { show(JSON.parse(pending)); } catch { /* ignore */ } }
  $('#pl-f', root).addEventListener('submit', async (e) => {
    e.preventDefault();
    const btn = e.submitter || $('button', e.target); btn.disabled = true;
    out.innerHTML = '<div class="skeleton" style="height:320px"></div>';
    try {
      const plan = await api('/api/itinerary/plan', { method: 'POST', body: {
        days: Number($('#p-days', root).value), base_area: $('#p-area', root).value, start_date: $('#p-date', root).value || null,
        budget_per_meal: Number($('#p-budget', root).value) || null, transport: $('#p-tr', root).value, include_snacks: $('#p-snk', root).checked,
        profile: { diet: $('#p-diet', root).value, spice_max: Number($('#p-spice', root).value), exclusions: $('#p-ex', root).value, allergies: $('#p-al', root).value,
          sustainability_priority: $('#p-sus', root).checked, protein_priority: $('#p-pro', root).checked } } });
      show(plan);
    } catch (err) { out.innerHTML = `<div class="notice bad">${esc(err.message)}</div>`; }
    btn.disabled = false;
  });
}
