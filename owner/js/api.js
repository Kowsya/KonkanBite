// API client and auth state.
const TOKEN = 'kbo_token', USER = 'kbo_user';

export const auth = {
  get token() { return localStorage.getItem(TOKEN); },
  get user() { try { return JSON.parse(localStorage.getItem(USER) || 'null'); } catch { return null; } },
  set(token, user) { localStorage.setItem(TOKEN, token); localStorage.setItem(USER, JSON.stringify(user)); },
  clear() { localStorage.removeItem(TOKEN); localStorage.removeItem(USER); },
};

function messageFrom(detail, status) {
  if (typeof detail === 'string') return detail;
  if (Array.isArray(detail) && detail.length) {
    const d = detail[0];
    const field = Array.isArray(d.loc) ? d.loc[d.loc.length - 1] : '';
    return field ? `Please check "${field}": ${d.msg}` : d.msg;
  }
  return status >= 500 ? 'Something went wrong on our side. Please try again.' : 'Request failed.';
}

export async function api(path, { method = 'GET', body, params } = {}) {
  let url = path;
  if (params) {
    const q = new URLSearchParams();
    Object.entries(params).forEach(([k, v]) => { if (v !== '' && v !== null && v !== undefined && v !== false) q.set(k, v); });
    const s = q.toString();
    if (s) url += (url.includes('?') ? '&' : '?') + s;
  }
  const headers = {};
  if (body !== undefined) headers['Content-Type'] = 'application/json';
  if (auth.token) headers.Authorization = `Bearer ${auth.token}`;
  let res;
  try {
    res = await fetch(url, { method, headers, body: body !== undefined ? JSON.stringify(body) : undefined });
  } catch {
    throw new Error('Cannot reach the server. Is it running?');
  }
  let data = null;
  try { data = await res.json(); } catch { /* empty body */ }
  if (!res.ok) {
    if (res.status === 401 && auth.token) { auth.clear(); window.dispatchEvent(new Event('kb-auth')); }
    const err = new Error(messageFrom(data && data.detail, res.status));
    err.status = res.status;
    throw err;
  }
  return data;
}

let areasCache = null;
export async function getAreas() { if (!areasCache) areasCache = await api('/api/areas'); return areasCache; }

export async function download(path, fallbackName = 'download') {
  let res;
  try { res = await fetch(path, { headers: auth.token ? { Authorization: `Bearer ${auth.token}` } : {} }); } catch { throw new Error('Cannot reach the server. Is it running?'); }
  if (!res.ok) { let d = null; try { d = await res.json(); } catch { /* none */ } throw new Error(messageFrom(d && d.detail, res.status)); }
  const m = /filename="?([^";]+)"?/.exec(res.headers.get('Content-Disposition') || '');
  const url = URL.createObjectURL(await res.blob());
  const a = Object.assign(document.createElement('a'), { href: url, download: m ? m[1] : fallbackName });
  document.body.appendChild(a); a.click(); a.remove(); setTimeout(() => URL.revokeObjectURL(url), 5000);
}
