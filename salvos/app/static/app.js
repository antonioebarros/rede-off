const app = document.getElementById('app');
const q = document.getElementById('q');

const esc = s => String(s ?? '').replace(/[&<>"']/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
const pct = it => Math.round((it.progress || 0) * 100);

async function api(url, opts = {}) {
  const init = { method: opts.method || 'GET', headers: {} };
  if (opts.method && opts.method !== 'GET') init.headers['X-Salvos'] = '1';
  if (opts.body !== undefined) { init.headers['Content-Type'] = 'application/json'; init.body = JSON.stringify(opts.body); }
  let r;
  try { r = await fetch(url, init); } catch { throw new Error('Não consegui falar com o servidor.'); }
  let data = null;
  try { data = await r.json(); } catch { /* sem corpo */ }
  if (!r.ok) {
    const d = data && data.detail;
    throw new Error(typeof d === 'string' ? d : r.status === 404 ? 'Não encontrado.' : 'Pedido inválido. Confira o endereço.');
  }
  return data;
}

// tamanho da letra do leitor (guardado no navegador)
const FS_KEY = 'salvos-fs';
function fontSize() {
  let n = 18;
  try { n = parseInt(localStorage.getItem(FS_KEY), 10) || 18; } catch { /* sem storage */ }
  return Math.min(28, Math.max(14, n));
}
function setFontSize(n) {
  n = Math.min(28, Math.max(14, n));
  document.documentElement.style.setProperty('--fs', n + 'px');
  try { localStorage.setItem(FS_KEY, String(n)); } catch { /* sem storage */ }
}
setFontSize(fontSize());

// imagem que não carrega some e deixa o texto do marcador à mostra
app.addEventListener('error', e => { if (e.target.tagName === 'IMG') e.target.remove(); }, true);

function applyWidths(root) {
  root.querySelectorAll('[data-w]').forEach(el => { el.style.width = el.dataset.w + '%'; });
}

function itemCard(it) {
  const p = pct(it);
  const meta = [it.site, `${it.minutes} min`, it.read ? 'lido' : (p >= 2 ? `${p}%` : '')].filter(Boolean).join(' · ');
  const img = it.image ? `<img src="/media/${it.id}/${it.image}" alt="" loading="lazy">` : '';
  const bar = !it.read && p >= 2 ? `<span class="bar"><i data-w="${p}"></i></span>` : '';
  return `<a class="card${it.read ? ' done' : ''}" href="#/a/${it.id}">
    <span class="thumb"><span class="ph">${esc(it.site || '')}</span>${img}${bar}</span>
    <span class="body"><span class="nm">${esc(it.title)}</span><span class="meta">${esc(meta)}</span></span>
  </a>`;
}

const section = (title, count, items) =>
  `<section class="sec"><h2 class="sec-title">${title}${count != null ? `<small>${count}</small>` : ''}</h2><div class="grid">${items}</div></section>`;

const crumbs = (...parts) => {
  let html = '<a href="#/">~/salvos</a>';
  parts.forEach(p => { html += `<span class="sep">/</span><span class="here">${esc(p)}</span>`; });
  return `<nav class="crumbs">${html}</nav>`;
};

/* ---------- início ---------- */

let tab = 'nao-lidos';

async function showHome(prefill) {
  app.innerHTML = `
    <form class="add" id="add">
      <label class="sr" for="url">Link para salvar</label>
      <input id="url" type="text" inputmode="url" placeholder="cole um link e aperte Enter" autocomplete="off" spellcheck="false">
      <button type="submit" id="add-btn">salvar</button>
    </form>
    <p class="msg" id="msg" role="status"></p>
    <div id="lists"></div>
    <p class="msg" id="tip"></p>`;
  const url = document.getElementById('url');
  if (prefill) {
    url.value = prefill;
    setMsg('Confirme o link e aperte Enter para salvar.');
  }
  url.focus();
  document.getElementById('add').addEventListener('submit', e => { e.preventDefault(); addLink(url.value.trim()); });
  fillTip();
  await loadLists();
}

function fillTip() {
  const tip = document.getElementById('tip');
  const a = document.createElement('a');
  a.textContent = '⇪ salvar no salvos';
  a.title = 'Arraste para a barra de favoritos';
  a.setAttribute('href', `javascript:(function(){location.href='${location.origin}/#/novo?u='+encodeURIComponent(location.href)})()`);
  tip.append('Atalho: arraste ', a, ' para a barra de favoritos e clique nele em qualquer página. ' +
    '(Alguns sites bloqueiam atalhos: nesses, copie o link e cole aqui.)');
}

function setMsg(text, isErr, link) {
  const el = document.getElementById('msg');
  if (!el) return;
  el.className = 'msg' + (isErr ? ' err' : '');
  el.textContent = text;
  if (link) {
    const a = document.createElement('a');
    a.href = link.href; a.textContent = link.text;
    el.append(' ', a);
  }
}

async function addLink(url) {
  if (!url) return;
  const btn = document.getElementById('add-btn');
  btn.disabled = true; btn.textContent = 'salvando…';
  setMsg('Baixando o texto e as imagens… pode levar alguns segundos.');
  try {
    const r = await api('/api/items', { method: 'POST', body: { url } });
    document.getElementById('url').value = '';
    if (location.hash.startsWith('#/novo')) history.replaceState(null, '', '#/');
    setMsg(r.existing ? 'Já estava salvo:' : 'Salvo:', false, { href: `#/a/${r.item.id}`, text: r.item.title });
    tab = 'nao-lidos';
    await loadLists();
  } catch (e) {
    setMsg(e.message, true);
  } finally {
    btn.disabled = false; btn.textContent = 'salvar';
  }
}

async function loadLists() {
  const box = document.getElementById('lists');
  if (!box) return;
  const [cont, all] = await Promise.all([
    api('/api/items?filter=lendo'),
    api(`/api/items?filter=${tab}`),
  ]);
  const c = all.counts;
  const tabs = [['nao-lidos', 'não lidos'], ['lidos', 'lidos'], ['todos', 'todos']]
    .map(([k, label]) => `<button type="button" class="tab${k === tab ? ' on' : ''}" data-tab="${k}">${label}<small>${c[k]}</small></button>`).join('');
  let html = '';
  if (cont.items.length && tab === 'nao-lidos') html += section('continuar lendo', null, cont.items.slice(0, 6).map(itemCard).join(''));
  html += `<section class="sec"><h2 class="sec-title">salvos</h2><div class="tabs">${tabs}</div>` +
    (all.items.length
      ? `<div class="grid">${all.items.map(itemCard).join('')}</div>`
      : `<p class="empty">${c.todos ? 'Nada por aqui.' : 'Nada salvo ainda. Cole um link acima: o texto e as imagens ficam guardados neste computador, para ler mesmo sem internet.'}</p>`) +
    '</section>';
  box.innerHTML = html;
  applyWidths(box);
  box.querySelectorAll('[data-tab]').forEach(b => b.addEventListener('click', () => { tab = b.dataset.tab; loadLists(); }));
}

/* ---------- busca ---------- */

async function showSearch(text) {
  q.value = text;
  const r = await api(`/api/items?filter=todos&q=${encodeURIComponent(text)}`);
  app.innerHTML = crumbs(`busca: ${text}`) + (r.items.length
    ? section('resultados', r.items.length, r.items.map(itemCard).join(''))
    : '<p class="empty">Nada encontrado nos seus salvos.</p>');
  applyWidths(app);
}

/* ---------- leitor ---------- */

let stopReader = () => {};

async function showReader(id) {
  const it = await api(`/api/items/${encodeURIComponent(id)}`);
  let safeUrl = '';
  try { const u = new URL(it.url); if (u.protocol === 'http:' || u.protocol === 'https:') safeUrl = u.href; } catch { /* sem link */ }
  const when = new Date(it.saved_at * 1000).toLocaleDateString('pt-BR');
  const by = [it.site, it.byline, `${it.minutes} min de leitura`, `salvo em ${when}`].filter(Boolean).join(' · ');
  app.innerHTML = crumbs(it.title) + `
    <div class="tools">
      ${safeUrl ? `<a class="btn" href="${esc(safeUrl)}" target="_blank" rel="noopener noreferrer">original ↗</a>` : ''}
      <button class="btn" type="button" data-act="read">${it.read ? 'marcar como não lido' : 'marcar como lido'}</button>
      <button class="btn" type="button" data-act="smaller" aria-label="Diminuir a letra">A−</button>
      <button class="btn" type="button" data-act="bigger" aria-label="Aumentar a letra">A+</button>
      <button class="btn danger right" type="button" data-act="delete">excluir</button>
    </div>
    <article class="reader">
      <h1>${esc(it.title)}</h1>
      <p class="byline">${esc(by)}</p>
      <div class="texto" id="texto">${it.html}</div>
      <p class="fim">— fim —</p>
    </article>`;
  window.scrollTo(0, 0);

  let isRead = it.read;
  let restoring = !it.read && it.progress > 0.02;
  const scrollMax = () => document.documentElement.scrollHeight - window.innerHeight;
  const restore = () => { if (restoring) window.scrollTo(0, it.progress * scrollMax()); };
  const stopRestore = () => { restoring = false; };
  restore();
  const texto = document.getElementById('texto');
  texto.addEventListener('load', restore, true);   // imagens mudam a altura da página
  const giveUp = setTimeout(stopRestore, 3000);
  ['wheel', 'touchmove', 'keydown'].forEach(ev => window.addEventListener(ev, stopRestore, { passive: true }));

  let timer;
  const sendProgress = async () => {
    const max = scrollMax();
    if (max <= 0) return;
    const p = Math.min(1, window.scrollY / max);
    const body = { progress: p };
    if (p >= 0.97 && !isRead) { body.read = true; isRead = true; }
    try { await api(`/api/items/${it.id}`, { method: 'PATCH', body }); } catch { /* tenta no próximo scroll */ }
  };
  const onScroll = () => { if (restoring) return; clearTimeout(timer); timer = setTimeout(sendProgress, 700); };
  window.addEventListener('scroll', onScroll, { passive: true });

  const onClick = async e => {
    const act = e.target.closest('[data-act]')?.dataset.act;
    if (!act) return;
    if (act === 'bigger') setFontSize(fontSize() + 2);
    if (act === 'smaller') setFontSize(fontSize() - 2);
    if (act === 'read') {
      isRead = !isRead;
      await api(`/api/items/${it.id}`, { method: 'PATCH', body: { read: isRead } });
      e.target.closest('[data-act]').textContent = isRead ? 'marcar como não lido' : 'marcar como lido';
    }
    if (act === 'delete' && confirm('Excluir este item e as imagens guardadas?')) {
      await api(`/api/items/${it.id}`, { method: 'DELETE' });
      location.hash = '#/';
    }
  };
  app.addEventListener('click', onClick);

  stopReader = () => {
    clearTimeout(timer); clearTimeout(giveUp);
    window.removeEventListener('scroll', onScroll);
    ['wheel', 'touchmove', 'keydown'].forEach(ev => window.removeEventListener(ev, stopRestore));
    app.removeEventListener('click', onClick);
    stopReader = () => {};
  };
}

/* ---------- navegação ---------- */

async function route() {
  stopReader();
  const [path, query] = location.hash.replace(/^#\/?/, '').split('?');
  const parts = path.split('/');
  try {
    if (parts[0] === 'a' && parts[1]) return await showReader(parts[1]);
    window.scrollTo(0, 0);
    if (parts[0] === 's') return await showSearch(decodeURIComponent(parts.slice(1).join('/')));
    if (parts[0] === 'novo') return await showHome(new URLSearchParams(query || '').get('u'));
    q.value = '';
    return await showHome();
  } catch (e) {
    app.innerHTML = crumbs('erro') + `<p class="empty">${esc(e.message)}</p>`;
  }
}

document.getElementById('f').addEventListener('submit', e => {
  e.preventDefault();
  const v = q.value.trim();
  location.hash = v ? '#/s/' + encodeURIComponent(v) : '#/';
});
document.addEventListener('keydown', e => {
  if (e.key === '/' && !/^(INPUT|TEXTAREA)$/.test(document.activeElement.tagName)) { e.preventDefault(); q.focus(); }
});
window.addEventListener('hashchange', route);
route();
