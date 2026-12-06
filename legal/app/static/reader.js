const $ = id => document.getElementById(id);
const path = new URLSearchParams(location.search).get('p');
const encPath = p => p.split('/').map(encodeURIComponent).join('/');

const title = (path || '').split('/').pop().replace(/\.epub$/i, '').replace(/_/g, ' ');
$('title').textContent = title;
document.title = title ? `${title} - lêgal` : 'lêgal';

$('back').onclick = () => (history.length > 1 ? history.back() : (location.href = '/'));

let fontSize = 110;
try { fontSize = parseInt(localStorage.getItem('livrex:fs'), 10) || 110; } catch {}

let book, rendition, cfi = null, percent = null, saveTimer;

function showMsg(text) {
  $('msg').textContent = text;
  $('msg').hidden = !text;
}

function showPercent() {
  $('pct').textContent = percent == null ? '' : Math.round(percent * 100) + '%';
}

function save() {
  if (!cfi) return;
  fetch('/api/progress', {
    method: 'PUT',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ path, cfi, percent }),
    keepalive: true,
  }).catch(() => {});
}

function setFont(delta) {
  fontSize = Math.max(80, Math.min(200, fontSize + delta));
  try { localStorage.setItem('livrex:fs', String(fontSize)); } catch {}
  if (rendition) rendition.themes.fontSize(fontSize + '%');
}

async function start() {
  if (!path) return showMsg('Livro não informado.');

  let saved = {};
  try { saved = await (await fetch('/api/progress?path=' + encodeURIComponent(path))).json(); } catch {}

  book = ePub('/files/' + encPath(path), { openAs: 'epub' });
  rendition = book.renderTo('viewer', { width: '100%', height: '100%', flow: 'paginated', spread: 'none' });

  // tema escuro da família; override vale mesmo quando o EPUB define as próprias cores
  rendition.themes.default({ img: { 'max-width': '100%' }, a: { color: '#56d28b' } });
  rendition.themes.override('color', '#e6e9ee');
  rendition.themes.override('background', '#0b0f13');
  rendition.themes.override('font-family', "Georgia, 'DejaVu Serif', serif");
  rendition.themes.override('line-height', '1.6');
  rendition.themes.fontSize(fontSize + '%');

  rendition.on('relocated', loc => {
    cfi = loc.start.cfi;
    if (book.locations.length()) {
      percent = book.locations.percentageFromCfi(cfi);
      showPercent();
    }
    clearTimeout(saveTimer);
    saveTimer = setTimeout(save, 700);
  });
  rendition.on('keyup', onKey);

  try {
    await rendition.display(saved.cfi || undefined);
    showMsg('');
  } catch {
    return showMsg('Não consegui abrir este EPUB.');
  }

  book.loaded.navigation.then(nav => {
    $('toc').innerHTML = nav.toc.map(item => tocLinks(item, false)).join('');
  });

  // % só fica disponível depois de calcular as posições do livro (roda em segundo plano)
  book.ready
    .then(() => book.locations.generate(1024))
    .then(() => {
      if (!cfi) return;
      percent = book.locations.percentageFromCfi(cfi);
      showPercent();
      save();
    })
    .catch(() => {});
}

function tocLinks(item, sub) {
  const href = item.href.replace(/"/g, '&quot;');
  const label = item.label.trim().replace(/[&<>]/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;' }[c]));
  const own = `<a href="#" data-href="${href}"${sub ? ' class="sub"' : ''}>${label}</a>`;
  return own + (item.subitems || []).map(s => tocLinks(s, true)).join('');
}

$('toc').addEventListener('click', e => {
  const a = e.target.closest('a[data-href]');
  if (!a) return;
  e.preventDefault();
  rendition.display(a.dataset.href);
  $('toc').hidden = true;
});
$('toc-btn').onclick = () => { $('toc').hidden = !$('toc').hidden; };

function onKey(e) {
  if (!rendition) return;
  if (e.key === 'ArrowRight' || e.key === 'PageDown') rendition.next();
  else if (e.key === 'ArrowLeft' || e.key === 'PageUp') rendition.prev();
  else if (e.key === 'Escape') $('toc').hidden = true;
}
document.addEventListener('keyup', onKey);

$('next').onclick = () => rendition && rendition.next();
$('prev').onclick = () => rendition && rendition.prev();
$('bigger').onclick = () => setFont(10);
$('smaller').onclick = () => setFont(-10);

addEventListener('pagehide', save);
start();
