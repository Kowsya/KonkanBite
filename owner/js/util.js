// Small helpers: DOM, escaping, markdown, toasts, modals, formatting.
export const $ = (s, r = document) => r.querySelector(s);
export const $$ = (s, r = document) => [...r.querySelectorAll(s)];

export function esc(s) {
  return String(s ?? '').replace(/[&<>"']/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
}

// Minimal, safe markdown: input is escaped first, then a small subset is converted.
export function md(text) {
  const lines = esc(text).split('\n');
  const out = [];
  let list = null;
  const inline = (t) => t
    .replace(/\*\*(.+?)\*\*/g, '<strong>$1</strong>')
    .replace(/(^|[^*])\*([^*\n]+)\*/g, '$1<em>$2</em>')
    .replace(/`([^`]+)`/g, '<code>$1</code>')
    .replace(/\[([^\]]+)\]\((https?:\/\/[^)\s]+)\)/g, '<a href="$2" target="_blank" rel="noopener noreferrer">$1</a>');
  const close = () => { if (list) { out.push(`</${list}>`); list = null; } };
  for (const raw of lines) {
    const line = raw.trimEnd();
    let m;
    if ((m = line.match(/^(#{1,4})\s+(.*)$/))) { close(); const n = Math.min(4, m[1].length + 1); out.push(`<h${n}>${inline(m[2])}</h${n}>`); }
    else if ((m = line.match(/^\s*[-*]\s+(.*)$/))) { if (list !== 'ul') { close(); out.push('<ul>'); list = 'ul'; } out.push(`<li>${inline(m[1])}</li>`); }
    else if ((m = line.match(/^\s*\d+\.\s+(.*)$/))) { if (list !== 'ol') { close(); out.push('<ol>'); list = 'ol'; } out.push(`<li>${inline(m[1])}</li>`); }
    else if (line.trim() === '') { close(); }
    else { close(); out.push(`<p>${inline(line)}</p>`); }
  }
  close();
  return out.join('');
}

export function toast(message, kind = 'info') {
  const el = document.createElement('div');
  el.className = `toast ${kind}`;
  el.textContent = message;
  $('#toasts').appendChild(el);
  setTimeout(() => el.remove(), 4800);
}

export function openModal(title, bodyHtml, { narrow = false, onMount } = {}) {
  const root = $('#modal-root');
  const overlay = document.createElement('div');
  overlay.className = 'overlay';
  overlay.innerHTML = `<div class="modal ${narrow ? 'narrow' : ''}" role="dialog" aria-modal="true" aria-label="${esc(title)}">
    <div class="modal-h"><h3>${esc(title)}</h3><button class="xbtn" aria-label="Close">&times;</button></div>
    <div class="modal-b">${bodyHtml}</div></div>`;
  root.appendChild(overlay);
  const close = () => { overlay.remove(); document.removeEventListener('keydown', onKey); };
  const onKey = (e) => { if (e.key === 'Escape') close(); };
  document.addEventListener('keydown', onKey);
  overlay.addEventListener('mousedown', (e) => { if (e.target === overlay) close(); });
  $('.xbtn', overlay).addEventListener('click', close);
  if (onMount) onMount(overlay, close);
  return { close, el: overlay };
}

export const inr = (n) => '\u20B9' + Number(n || 0).toLocaleString('en-IN');
export const cap = (s) => (s ? s[0].toUpperCase() + s.slice(1) : '');
export const dietLabel = (d) => ({ non_veg: 'Non-veg', vegan: 'Vegan', vegetarian: 'Vegetarian', eggetarian: 'Egg', pescatarian: 'Pescatarian' }[d] || d);
export const dietClass = (d) => ({ vegan: 'green', vegetarian: 'green', eggetarian: 'gold', pescatarian: 'blue', non_veg: 'terra' }[d] || '');
export const dishIcon = (c) => ({ main: '\uD83C\uDF5B', dessert: '\uD83C\uDF6E', drink: '\uD83E\uDD65', breakfast: '\uD83E\uDD5E', side: '\uD83E\uDD57' }[c] || '\uD83C\uDF7D\uFE0F');
export const venueIcon = (t) => ({ bakery: '\uD83E\uDD56', thali: '\uD83C\uDF71', cafe: '\u2615', shack: '\uD83C\uDFD6\uFE0F', 'cloud kitchen': '\uD83E\uDD61', 'market stall': '\uD83E\uDDFA', 'farm lunch': '\uD83C\uDF3E', 'tea stall': '\uD83C\uDF75' }[t] || '\uD83C\uDF7D\uFE0F');
export const spice = (n) => `<span class="spice" title="Spice ${n}/5">${'\u25CF'.repeat(n)}<i>${'\u25CF'.repeat(5 - n)}</i></span>`;
export const mealIcon = (m) => ({ breakfast: '\uD83C\uDF05', lunch: '\u2600\uFE0F', snack: '\uD83E\uDDC1', dinner: '\uD83C\uDF19' }[m] || '');
export const todayISO = () => new Date(Date.now() - new Date().getTimezoneOffset() * 60000).toISOString().slice(0, 10);
export const uid = () => (crypto.randomUUID ? crypto.randomUUID().replace(/-/g, '').slice(0, 24) : String(Math.random()).slice(2) + Date.now());
export const debounce = (fn, ms = 250) => { let t; return (...a) => { clearTimeout(t); t = setTimeout(() => fn(...a), ms); }; };
export const prettyArea = (id) => String(id || '').replace(/-/g, ' ').replace(/\b\w/g, (c) => c.toUpperCase());
