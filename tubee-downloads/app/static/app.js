const $ = id => document.getElementById(id);
const esc = s => String(s ?? '').replace(/[&<>"']/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
const lsGet = (k, d = '') => { try { return localStorage.getItem(k) ?? d; } catch { return d; } };
const lsSet = (k, v) => { try { localStorage.setItem(k, v); } catch {} };

let cfg = { music: false, tubee_url: '', yt_dlp: '' };
let info = null;           // resultado da análise atual
let pollTimer = null;

async function api(url, opts = {}) {
  const init = { method: opts.method || 'GET', headers: {} };
  if (init.method !== 'GET') init.headers['X-DL'] = '1';
  if (opts.body !== undefined) { init.headers['Content-Type'] = 'application/json'; init.body = JSON.stringify(opts.body); }
  let r;
  try { r = await fetch(url, init); } catch { throw new Error('Não consegui falar com o servidor.'); }
  let data = null;
  try { data = await r.json(); } catch { /* sem corpo */ }
  if (!r.ok) {
    const d = data && data.detail;
    throw new Error(typeof d === 'string' ? d : 'Pedido inválido. Confira o link e as opções.');
  }
  return data;
}

function setMsg(text, isErr) {
  const m = $('msg');
  m.textContent = text || '';
  m.className = 'msg' + (isErr ? ' err' : '');
}

const fmtDur = s => {
  if (!s) return '';
  s = Math.round(s);
  const h = Math.floor(s / 3600), m = Math.floor((s % 3600) / 60), x = s % 60;
  return h ? `${h}:${String(m).padStart(2, '0')}:${String(x).padStart(2, '0')}` : `${m}:${String(x).padStart(2, '0')}`;
};
const fmtSpeed = b => (b ? (b >= 1048576 ? `${(b / 1048576).toFixed(1)} MB/s` : `${Math.round(b / 1024)} KB/s`) : '');
const fmtEta = s => (s == null ? '' : s >= 60 ? `faltam ${Math.floor(s / 60)} min ${s % 60} s` : `faltam ${s} s`);

/* ---------- analisar ---------- */

async function analyze(url) {
  if (!url) return;
  const btn = $('analyze-btn');
  btn.disabled = true; btn.textContent = 'analisando…';
  setMsg('Consultando o vídeo (ainda não baixa nada)…');
  $('preview').hidden = true;
  try {
    const playlist = Boolean($('want-pl') && $('want-pl').checked);
    info = await api('/api/analyze', { method: 'POST', body: { url, playlist } });
    setMsg('');
    await renderPreview();
  } catch (e) {
    info = null;
    setMsg(e.message, true);
  } finally {
    btn.disabled = false; btn.textContent = 'analisar';
  }
}

async function renderPreview() {
  const isPl = Boolean(info.is_playlist);
  const canVideo = info.has_video, canAudio = info.has_audio && cfg.music;
  const kind = canVideo ? 'video' : 'audio';
  const countTxt = isPl ? `${info.entries.length} vídeos` : '';
  const sub = [isPl ? 'Playlist' : '', countTxt, info.uploader, fmtDur(info.duration), info.site].filter(Boolean).join(' · ');
  const quals = ['<option value="">automática (até 1080p, H.264)</option>']
    .concat(info.qualities.map(q => `<option value="${q.height}">${q.height}p${q.h264 ? '' : ' (sem H.264)'}</option>`)).join('');
  const audio = !isPl && info.audio.length >= 2
    ? `<label class="opt"><span>faixa de áudio</span><select id="alang">${info.audio.map(a =>
      `<option value="${a.default ? '' : esc(a.lang)}">${esc(a.label)}${a.default ? ' (original)' : ''}</option>`).join('')}</select></label>` : '';
  const subs = !isPl && info.subs.length
    ? `<div class="opt wide" id="subs-box"><span class="legend">legendas (opcional)</span><div class="choices">${info.subs.slice(0, 12).map(s =>
      `<label><input type="checkbox" name="sub" value="${esc(s.lang)}">${esc(s.label)}</label>`).join('')}</div></div>` : '';
  const plBox = isPl ? `
    <div class="pl-box">
      <div class="pl-head">
        <span id="pl-count">${info.entries.length} selecionados</span>
        <div class="pl-acts">
          <button class="btn btn-ghost" type="button" id="pl-all">todos</button>
          <button class="btn btn-ghost" type="button" id="pl-none">nenhum</button>
        </div>
      </div>
      <ul class="pl-list">${info.entries.map((e, i) => `
        <li class="pl-item"><label>
          <input type="checkbox" name="pl-item" value="${i}" checked>
          <span class="pl-t">${i + 1}. ${esc(e.title)}</span>
          ${e.duration ? `<span class="pl-d">${fmtDur(e.duration)}</span>` : ''}
        </label></li>`).join('')}
      </ul>
    </div>` : '';
  const safePlFolder = isPl ? String(info.title || '').replace(/[<>:"/\\|?*\x00-\x1f]/g, '').replace(/^\.+/, '').trim().slice(0, 80) : '';
  const roOpen = lsGet('dl_ro_open') === '1' ? 'open' : '';
  $('preview').innerHTML = `
    <form class="prev" id="dlform">
      <div class="pv-head">
        ${info.thumbnail ? `<img class="pv-thumb" src="${esc(info.thumbnail)}" alt="">` : ''}
        <div><h2 class="pv-title">${esc(info.title)}</h2><p class="pv-sub">${esc(sub)}</p></div>
      </div>
      <div class="opts">
        <div class="opt wide"><span class="legend">o que baixar</span><div class="choices">
          <label class="${canVideo ? '' : 'off'}"><input type="radio" name="kind" value="video" ${kind === 'video' ? 'checked' : ''} ${canVideo ? '' : 'disabled'}>Vídeo (MP4)</label>
          <label class="${canAudio ? '' : 'off'}" title="${cfg.music ? '' : 'Pasta de músicas desabilitada'}"><input type="radio" name="kind" value="audio" ${kind === 'audio' ? 'checked' : ''} ${canAudio ? '' : 'disabled'}>Só áudio (M4A)</label>
        </div></div>
        <label class="opt" id="q-box"><span>qualidade</span><select id="qual">${quals}</select><p class="hint" id="q-hint"></p></label>
        ${audio}
        ${subs}
      </div>
      <details class="ro-box" id="ro-box" ${roOpen}>
        <summary><span>Rede Off / Pasta de destino</span><span id="dest-summary" class="ro-cur"></span></summary>
        <div class="ro-body">
          <label class="opt"><span>salvar na pasta</span><select id="dest"></select></label>
          <label class="opt"><span>ou criar subpasta nova</span><input type="text" id="newf" maxlength="100" value="${esc(safePlFolder)}" placeholder="(opcional)" autocomplete="off"></label>
        </div>
      </details>
      ${plBox}
      <div class="go"><button class="btn btn-primary" type="submit" id="go">${isPl ? `baixar ${info.entries.length} itens` : 'baixar'}</button><button class="btn" type="button" id="cancel-prev">fechar</button></div>
    </form>`;
  $('preview').hidden = false;
  $('ro-box').addEventListener('toggle', e => lsSet('dl_ro_open', e.target.open ? '1' : '0'));
  await applyKind();
}

const currentKind = () => document.querySelector('input[name=kind]:checked')?.value || 'video';

function updateDestSummary() {
  const s = $('dest-summary'); if (!s) return;
  const rel = [$('dest')?.value, $('newf')?.value.trim()].filter(Boolean).join(' / ');
  s.textContent = rel || 'pasta padrão';
}

async function applyKind() {
  const kind = currentKind();
  $('q-box').hidden = kind !== 'video';
  const sb = $('subs-box'); if (sb) sb.hidden = kind !== 'video';
  const lib = kind === 'video' ? 'videos' : 'music';
  const sel = $('dest');
  sel.innerHTML = '<option value="">carregando…</option>';
  try {
    const { folders } = await api(`/api/folders?lib=${lib}`);
    sel.innerHTML = folders.map(f => `<option value="${esc(f)}">${f ? esc(f.split('/').join(' / ')) : '(pasta padrão)'}</option>`).join('');
    const saved = lsGet(`dl_dest_${kind}`);
    if (saved && folders.includes(saved)) sel.value = saved;
  } catch (e) { sel.innerHTML = '<option value="">(erro ao listar pastas)</option>'; setMsg(e.message, true); }
  updateDestSummary();
  updateQualityHint();
}

function updateQualityHint() {
  const h = $('q-hint'); if (!h) return;
  const v = parseInt($('qual').value, 10);
  const q = info.qualities.find(x => x.height === v);
  h.className = 'hint' + (q && !q.h264 ? ' warn' : '');
  h.textContent = q && !q.h264 ? 'Sem H.264 nessa qualidade: pode engasgar em PCs mais antigos.'
    : (info.qualities.length ? 'H.264 toca bem em qualquer navegador e celular.' : '');
}

function updatePlaylistCount() {
  if (!info || !info.is_playlist) return;
  const n = document.querySelectorAll('input[name=pl-item]:checked').length;
  const c = $('pl-count'); if (c) c.textContent = `${n} selecionados`;
  const g = $('go');
  if (g) {
    g.textContent = `baixar ${n} ${n === 1 ? 'item' : 'itens'}`;
    g.disabled = n === 0;
  }
}

async function startDownload(ev) {
  ev.preventDefault();
  const kind = currentKind();
  const btn = $('go'); btn.disabled = true;
  const rel = [$('dest').value, $('newf').value.trim()].filter(Boolean).join('/');
  const subs = [...document.querySelectorAll('input[name=sub]:checked')].map(i => i.value);
  const lang = $('alang') ? ($('alang').value || null) : null;
  const h = parseInt($('qual').value, 10);
  try {
    if (info.is_playlist) {
      const items = [...document.querySelectorAll('input[name=pl-item]:checked')].map(cb => {
        const e = info.entries[parseInt(cb.value, 10)];
        return { url: e.url, title: e.title, thumb: e.thumbnail || '' };
      });
      if (!items.length) throw new Error('Selecione ao menos um vídeo da playlist.');
      const res = await api('/api/downloads/batch', { method: 'POST', body: {
        items, kind, lib: kind === 'video' ? 'videos' : 'music',
        height: kind === 'video' && h ? h : null, lang, subs: kind === 'video' ? subs : [], dest: rel } });
      $('preview').hidden = true; $('url').value = ''; info = null;
      setMsg(`${res.count} itens adicionados à fila.`);
    } else {
      await api('/api/downloads', { method: 'POST', body: {
        url: info.url, title: info.title, thumb: info.thumbnail || '', kind, lib: kind === 'video' ? 'videos' : 'music',
        height: kind === 'video' && h ? h : null, lang, subs: kind === 'video' ? subs : [], dest: rel } });
      $('preview').hidden = true; $('url').value = ''; info = null;
      setMsg('Adicionado à fila.');
    }
    await loadJobs();
  } catch (e) { setMsg(e.message, true); btn.disabled = false; }
}

/* ---------- fila ---------- */

const ACTIVE = ['fila', 'baixando', 'processando'];

function jobCard(j) {
  const pct = Math.round((j.progress || 0) * 100);
  const where = `${j.lib === 'music' ? 'músicas' : 'vídeos'}/${j.dest || ''}`.replace(/\/$/, '');
  let state = '', bar = '';
  if (j.status === 'fila') state = 'na fila';
  else if (j.status === 'baixando') {
    state = [`baixando ${pct}%`, fmtSpeed(j.speed), fmtEta(j.eta)].filter(Boolean).join(' · ');
    bar = `<div class="bar-p"><i data-w="${pct}"></i></div>`;
  } else if (j.status === 'processando') { state = 'juntando e convertendo…'; bar = '<div class="bar-p"><i data-w="99"></i></div>'; }
  else if (j.status === 'pronto') state = `pronto: ${j.filename}`;
  else if (j.status === 'erro') state = j.error || 'erro';
  else state = 'cancelado';
  const dlBtn = j.status === 'pronto'
    ? `<a class="btn btn-ghost" href="/api/downloads/${esc(j.id)}/file" download>baixar</a>`
    : '';
  const act = ACTIVE.includes(j.status)
    ? `<button class="btn btn-ghost btn-danger j-act" type="button" data-cancel="${j.id}">cancelar</button>`
    : `<div class="j-acts">${dlBtn}<button class="btn btn-ghost" type="button" data-remove="${j.id}">remover</button></div>`;
  return `<li class="job st-${j.status}">
    ${j.thumb ? `<img class="j-thumb" src="${esc(j.thumb)}" alt="">` : ''}
    <div class="j-body"><p class="j-title">${esc(j.title)}</p>
      <p class="j-meta">${j.kind === 'audio' ? 'áudio' : (j.height ? j.height + 'p' : 'vídeo')} · ${esc(where)}</p>
      <p class="j-state">${esc(state)}</p>${bar}</div>${act}</li>`;
}

async function loadJobs() {
  clearTimeout(pollTimer);
  let list = [];
  try { list = (await api('/api/downloads')).jobs; } catch { /* tenta de novo no próximo ciclo */ }
  $('jobs').innerHTML = list.map(jobCard).join('');
  $('jobs').querySelectorAll('[data-w]').forEach(el => { el.style.width = el.dataset.w + '%'; });
  $('jobs-empty').hidden = list.length > 0;
  $('clear').hidden = !list.some(j => !ACTIVE.includes(j.status));
  pollTimer = setTimeout(loadJobs, list.some(j => ACTIVE.includes(j.status)) ? 1500 : 6000);
}

/* ---------- eventos ---------- */

$('analyze').addEventListener('submit', e => { e.preventDefault(); analyze($('url').value.trim()); });
$('preview').addEventListener('submit', e => { if (e.target.id === 'dlform') startDownload(e); });
$('preview').addEventListener('change', e => {
  if (e.target.name === 'kind') applyKind();
  if (e.target.id === 'qual') updateQualityHint();
  if (e.target.name === 'pl-item') updatePlaylistCount();
  if (e.target.id === 'dest') { lsSet(`dl_dest_${currentKind()}`, e.target.value); updateDestSummary(); }
});
$('preview').addEventListener('input', e => {
  if (e.target.id === 'newf') updateDestSummary();
});
$('preview').addEventListener('click', e => {
  if (e.target.id === 'cancel-prev') { $('preview').hidden = true; info = null; }
  if (e.target.id === 'pl-all') {
    document.querySelectorAll('input[name=pl-item]').forEach(cb => { cb.checked = true; });
    updatePlaylistCount();
  }
  if (e.target.id === 'pl-none') {
    document.querySelectorAll('input[name=pl-item]').forEach(cb => { cb.checked = false; });
    updatePlaylistCount();
  }
});
$('jobs').addEventListener('click', async e => {
  const c = e.target.closest('[data-cancel]'), r = e.target.closest('[data-remove]');
  try {
    if (c) await api(`/api/downloads/${c.dataset.cancel}/cancel`, { method: 'POST' });
    if (r) await api(`/api/downloads/${r.dataset.remove}`, { method: 'DELETE' });
    if (c || r) await loadJobs();
  } catch (err) { setMsg(err.message, true); }
});
$('clear').addEventListener('click', async () => { try { await api('/api/downloads', { method: 'DELETE' }); await loadJobs(); } catch (err) { setMsg(err.message, true); } });

(async function init() {
  try {
    cfg = await api('/api/config');
    if (cfg.tubee_url) { const a = $('tubee-link'); a.href = cfg.tubee_url; a.hidden = false; }
    $('foot').textContent = `yt-dlp ${cfg.yt_dlp}`;
  } catch { /* segue sem a configuração */ }
  const u = new URLSearchParams(location.search).get('u');   // atalho: /?u=LINK
  if (u) { $('url').value = u; history.replaceState(null, '', '/'); }
  $('url').focus();
  loadJobs();
})();
