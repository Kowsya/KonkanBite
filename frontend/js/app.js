// App shell: router, navigation, footer, auth guard.
import { api, auth } from './api.js';
import { $, $$, esc, toast } from './util.js';
import * as p1 from './pages1.js';
import * as p2 from './pages2.js';

const main = $('#main');
const ROUTES = {
  '/': { fn: (q) => p1.home(main, q) },
  '/discover': { fn: (q) => p1.discover(main, q) },
  '/planner': { fn: () => p1.planner(main) },
  '/chat': { fn: () => p2.chat(main), auth: 'tourist' },
  '/bookings': { fn: () => p2.bookings(main), auth: 'tourist' },
  '/profile': { fn: () => p2.profile(main), auth: 'tourist' },
  '/book': { fn: () => p1.book(main) },
  '/login': { fn: (q) => p2.login(main, q) },
};

function parseHash() {
  const raw = location.hash.slice(1) || '/';
  const [path, qs] = raw.split('?');
  return { path: path || '/', query: new URLSearchParams(qs || '') };
}

function renderNav() {
  const { path } = parseHash();
  const u = auth.user;
  const link = (href, label) => `<a href="#${href}" class="${path === href ? 'active' : ''}">${label}</a>`;
  let links = '';
  links = link('/', 'Home') + link('/discover', 'Discover') + link('/book', 'Book a table') + link('/planner', 'Planner') + link('/chat', 'Ask KonkanBite') + (u ? link('/bookings', 'My bookings') + link('/profile', 'Profile') : '');
  const right = u ? `<span class="avatar" title="${esc(u.email)}" aria-hidden="true">${esc((u.name || '?')[0].toUpperCase())}</span><button class="link" id="logout">Sign out</button>` : '<a class="btn sm" href="#/login">Sign in</a>';
  $('#nav').innerHTML = `<div class="nav-in"><a class="brand" href="#/">${p1.Logo}<span>KonkanBite<small>AI &middot; Goa</small></span></a>
    <button class="burger" id="burger" aria-label="Menu" aria-expanded="false">\u2630</button><nav class="links" id="links" aria-label="Main">${links}${right}</nav></div>`;
  $('#burger').addEventListener('click', (e) => { const o = $('#links').classList.toggle('open'); e.currentTarget.setAttribute('aria-expanded', o); });
  $$('#links a').forEach((a) => a.addEventListener('click', () => $('#links').classList.remove('open')));
  const lo = $('#logout');
  if (lo) lo.addEventListener('click', () => { auth.clear(); renderNav(); toast('Signed out'); location.hash = '#/'; });
}

function renderFooter() {
  $('#footer').innerHTML = `<div class="wrap"><div><strong style="color:#fff">KonkanBite AI</strong><br>Personalised, sustainable Goan food discovery.</div>
    <div class="small" style="max-width:520px">Restaurant details are provided by their owners and places marked live come from Google. Hours and prices can change, and sustainability evidence is stated by the restaurants. For allergies, always confirm directly with the restaurant.</div></div>`;
}

let token = 0;
async function route() {
  const my = ++token;
  const { path, query } = parseHash();
  const r = ROUTES[path] || ROUTES['/'];
  const u = auth.user;
  if (r.auth && !u) { location.replace('#/login?next=' + encodeURIComponent(path)); return; }
  if (r.auth === 'tourist' && u.role === 'restaurant') { auth.clear(); location.replace('#/login'); return; }
  renderNav();
  main.innerHTML = '<div class="wrap page"><div class="grid g3"><div class="skeleton"></div><div class="skeleton"></div><div class="skeleton"></div></div></div>';
  try {
    await r.fn(query);
    if (my !== token) return;
    window.scrollTo({ top: 0 });
    document.title = 'KonkanBite AI';
  } catch (e) {
    if (my !== token) return;
    main.innerHTML = `<div class="wrap page"><div class="notice bad"><strong>Something went wrong.</strong> ${esc(e.message)}</div></div>`;
  }
}

window.addEventListener('hashchange', route);
window.addEventListener('kb-auth', () => { renderNav(); if (!auth.token) location.hash = '#/login'; });
renderFooter();
route();
