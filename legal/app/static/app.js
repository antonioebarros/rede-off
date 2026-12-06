const app = document.getElementById('app');
const q = document.getElementById('q');

const esc = s => String(s).replace(/[&<>"']/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
const encPath = p => p.split('/').map(encodeURIComponent).join('/');
const plural = (n, one, many) => `${n} ${n === 1 ? one : many}`;

// Falhas "transient" (servidor fora do ar, reiniciando, erro 5xx) são tentadas de novo sozinhas.
async function api(url) {
  let r;
  try { r = await fetch(url); }
  catch { throw Object.assign(new Error('Sem conexão com o servidor.'), { transient: true }); }
  if (!r.ok) {
    throw Object.assign(new Error(r.status === 404 ? 'Não encontrado.' : 'Erro ao falar com o servidor.'),
      { transient: r.status >= 500 });
  }
  return r.json();
}

// EPUB abre no leitor do Livrex; PDF abre no leitor embutido do navegador
const bookHref = b => (b.type === 'epub' ? `/reader.html?p=${encodeURIComponent(b.path)}` : `/files/${encPath(b.path)}`);
const bookAttrs = b => (b.type === 'pdf' ? ' target="_blank" rel="noopener"' : '');
const pct = b => (b.percent ? Math.round(b.percent * 100) : 0);
const coverImg = path => `<img src="/covers/${encPath(path)}" alt="" loading="lazy" onerror="this.remove()">`;
const progressBar = b => (pct(b) ? `<span class="bar"><i style="width:${pct(b)}%"></i></span>` : '');

function bookCard(b, showFolder) {
  const meta = [showFolder && b.folder, b.type + (pct(b) ? ` ${pct(b)}%` : '')].filter(Boolean).join(' · ');
  return `<a class="card${b.private ? ' private' : ''}" href="${bookHref(b)}"${bookAttrs(b)}>
    <span class="cover"><span class="ph"><b>${esc(b.title)}</b></span>${coverImg(b.path)}${progressBar(b)}</span>
    <span class="body"><span class="nm">${esc(b.title)}</span><span class="meta">${esc(meta)}</span></span>
  </a>`;
}

function recentCard(b) {
  const meta = [b.folder, pct(b) ? `${pct(b)}%` : ''].filter(Boolean).join(' · ');
  return `<a class="card${b.private ? ' private' : ''}" href="${bookHref(b)}"${bookAttrs(b)}>
    <span class="thumb"><span class="shelf"><span class="mini">${coverImg(b.path)}</span></span>${progressBar(b)}</span>
    <span class="body"><span class="nm">${esc(b.title)}</span><span class="meta">${esc(meta)}</span></span>
  </a>`;
}

function folderCard(f) {
  const minis = (f.previews || []).map(p => `<span class="mini">${coverImg(p)}</span>`).join('');
  return `<a class="card${f.private ? ' private' : ''}" href="#/c/${encodeURIComponent(f.path)}">
    <span class="thumb"><span class="shelf">${minis}</span></span>
    <span class="body"><span class="nm">${esc(f.name)}</span><span class="meta">${plural(f.count, 'livro', 'livros')}${f.private ? ' · cofre' : ''}</span></span>
  </a>`;
}

const section = (title, count, gridClass, items) =>
  `<section class="sec"><h2 class="sec-title">${title}${count != null ? `<small>${count}</small>` : ''}</h2><div class="grid ${gridClass}">${items}</div></section>`;

function crumbsLine(crumbs, last) {
  let html = `<a href="#/">~/livros</a>`;
  crumbs.forEach((c, i) => {
    const isLast = !last && i === crumbs.length - 1;
    html += `<span class="sep">/</span>` + (isLast
      ? `<span class="here">${esc(c.name)}</span>`
      : `<a href="#/c/${encodeURIComponent(c.path)}">${esc(c.name)}</a>`);
  });
  if (last) html += `<span class="sep">/</span><span class="here">${esc(last)}</span>`;
  return `<nav class="crumbs">${html}</nav>`;
}

async function showFolder(path) {
  const [d, recent] = await Promise.all([
    api('/api/browse?path=' + encodeURIComponent(path)),
    path ? null : api('/api/recent').catch(() => ({ books: [] })),
  ]);
  let html = path ? crumbsLine(d.crumbs) : '';
  if (recent && recent.books.length) html += section('continuar lendo', null, '', recent.books.map(recentCard).join(''));
  if (d.folders.length) html += section(path ? 'subcategorias' : 'categorias', d.folders.length, '', d.folders.map(folderCard).join(''));
  if (d.books.length) html += section('livros', d.books.length, 'books', d.books.map(b => bookCard(b, false)).join(''));
  if (!d.folders.length && !d.books.length) {
    html += path
      ? `<p class="empty">Esta pasta não tem PDF nem EPUB.</p>`
      : `<p class="empty">Nenhum livro encontrado. Confira se <code>LIVREX_BOOKS</code> no arquivo <code>.env</code> aponta para a pasta certa e se ela tem PDFs ou EPUBs.</p>`;
  }
  app.innerHTML = html;
}

async function showSearch(term) {
  const d = await api('/api/search?q=' + encodeURIComponent(term));
  app.innerHTML = crumbsLine([], `busca: ${term}`) + (d.books.length
    ? section('resultados', d.books.length, 'books', d.books.map(b => bookCard(b, true)).join(''))
    : `<p class="empty">Nada encontrado para "${esc(term)}".</p>`);
}

let routeSeq = 0, retryTimer;

async function route() {
  clearTimeout(retryTimer);
  const mine = ++routeSeq;
  const h = location.hash.replace(/^#\/?/, '');
  const i = h.indexOf('/');
  const kind = i < 0 ? h : h.slice(0, i);
  const arg = i < 0 ? '' : decodeURIComponent(h.slice(i + 1));
  try {
    if (kind === 'busca') {
      if (document.activeElement !== q) q.value = arg;
      await showSearch(arg);
    } else {
      if (document.activeElement !== q) q.value = '';
      await showFolder(kind === 'c' ? arg : '');
    }
  } catch (err) {
    if (mine !== routeSeq) return; // o usuário já foi para outra página
    app.innerHTML = `<p class="empty">${esc(err.message)}` + (err.transient
      ? `<br><small>Tentando de novo em alguns segundos...</small><br><button type="button" class="btn" id="retry">tentar agora</button>`
      : '') + `</p>`;
    if (err.transient) retryTimer = setTimeout(route, 5000);
  }
  window.scrollTo(0, 0);
}

app.addEventListener('click', e => { if (e.target.closest('#retry')) route(); });
addEventListener('online', () => { if (document.getElementById('retry')) route(); });

function goSearch() {
  const v = q.value.trim();
  location.hash = v ? '#/busca/' + encodeURIComponent(v) : '#/';
}

let timer;
q.addEventListener('input', () => { clearTimeout(timer); timer = setTimeout(goSearch, 300); });
document.getElementById('f').addEventListener('submit', e => { e.preventDefault(); clearTimeout(timer); goSearch(); });

// "/" foca a busca, como no Tubee
document.addEventListener('keydown', e => {
  if (e.key === '/' && !/^(INPUT|TEXTAREA)$/.test(document.activeElement.tagName)) {
    e.preventDefault();
    q.focus();
  }
});

/* ---------- cofre ---------- */
const vaultBtn = document.getElementById('vault-btn');
const vaultDlg = document.getElementById('vault-dlg');
const vaultForm = document.getElementById('vault-form');
const vaultMsg = document.getElementById('vault-msg');
const pinInput = document.getElementById('pin');
const vault = { configured: false, unlocked: false };

function paintVault() {
  vaultBtn.classList.toggle('open', vault.unlocked);
  vaultBtn.title = vault.unlocked ? 'cofre aberto (clique para trancar)' : '';
}

async function loadVault() {
  try { Object.assign(vault, await api('/api/vault')); } catch {}
  paintVault();
}

async function post(url, body) {
  try {
    const r = await fetch(url, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: body ? JSON.stringify(body) : undefined,
    });
    return { ok: r.ok, data: await r.json().catch(() => ({})) };
  } catch {
    return { ok: false, data: { detail: 'Sem conexão com o servidor.' } };
  }
}

function goHome() {
  if (location.hash && location.hash !== '#/') location.hash = '#/';
  else route();
}

vaultBtn.addEventListener('click', async () => {
  if (vault.unlocked) {
    await post('/api/vault/lock');
    vault.unlocked = false;
    paintVault();
    goHome();
    return;
  }
  await loadVault(); // o PIN pode ter sido definido depois que a página abriu
  vaultForm.classList.toggle('nopin', !vault.configured);
  vaultMsg.textContent = vault.configured ? '' : 'O cofre ainda não tem PIN. No terminal do PC, rode ./livrex.sh pin';
  pinInput.value = '';
  vaultDlg.showModal();
  if (vault.configured) pinInput.focus();
});

pinInput.addEventListener('input', () => { pinInput.value = pinInput.value.replace(/\D/g, ''); });
document.getElementById('vault-cancel').addEventListener('click', () => vaultDlg.close());

vaultForm.addEventListener('submit', async e => {
  e.preventDefault();
  if (!vault.configured) return vaultDlg.close();
  const { ok, data } = await post('/api/vault/unlock', { pin: pinInput.value });
  if (ok) {
    vault.unlocked = true;
    paintVault();
    vaultDlg.close();
    route();
  } else {
    vaultMsg.textContent = data.detail || 'Não foi possível abrir o cofre.';
    pinInput.value = '';
    pinInput.focus();
  }
});

window.addEventListener('hashchange', route);
loadVault();
route();
