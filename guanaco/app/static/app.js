const $ = s => document.querySelector(s);
const log = $('#log'), input = $('#input'), send = $('#send'), sel = $('#model');
const chips = $('#chips'), fileIn = $('#file'), attachBtn = $('#attach');
const modelsModal = $('#models-modal');
const MAX = 6;

const PRESETS = [
  { name: 'llama3.2:1b', size: '~1.3 GB', desc: 'Super leve e muito rápido para chat geral' },
  { name: 'llama3.2:3b', size: '~2.0 GB', desc: 'Ótimo equilíbrio entre velocidade e qualidade' },
  { name: 'qwen2.5:1.5b', size: '~1.0 GB', desc: 'Excelente em português, lógica e código' },
  { name: 'deepseek-r1:1.5b', size: '~1.1 GB', desc: 'Modelo de raciocínio passo a passo' },
  { name: 'gemma3:4b', size: '~3.3 GB', desc: 'Texto e visão (aceita imagens)' },
  { name: 'moondream', size: '~1.7 GB', desc: 'Visão leve para analisar imagens' }
];

let convId = null, ctrl = null, models = [], detailedModels = [], atts = [];
let pullCtrl = null, pulling = false, ollamaOk = false;
const visionCache = {};

const api = async (url, opts = {}) => {
  const r = await fetch(url, { headers: { 'Content-Type': 'application/json' }, ...opts });
  if (!r.ok) {
    let msg = await r.text();
    try { msg = JSON.parse(msg).detail || msg; } catch {}
    throw new Error(msg || String(r.status));
  }
  return r.json();
};

const esc = s => s.replace(/[&<>]/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;' }[c]));
const hhmm = ts => new Date(ts * 1000).toLocaleTimeString('pt-BR', { hour: '2-digit', minute: '2-digit' });

function formatBytes(bytes) {
  if (!bytes || bytes <= 0) return '—';
  const units = ['B', 'KB', 'MB', 'GB', 'TB'];
  let i = 0, v = bytes;
  while (v >= 1024 && i < units.length - 1) { v /= 1024; i++; }
  return `${v.toFixed(i >= 2 ? 1 : 0)} ${units[i]}`;
}

let noteTimer;
function note(msg) {
  const n = $('#note');
  n.textContent = msg;
  clearTimeout(noteTimer);
  noteTimer = setTimeout(() => { n.textContent = ''; }, 6000);
}

function fill(d, role, text, ts, cursor, files = []) {
  if (role === 'user') {
    d.textContent = '';
    if (files.length) {
      const w = document.createElement('div');
      w.className = 'atts';
      for (const a of files) {
        if (a.kind === 'image' && a.src) {
          const im = document.createElement('img');
          im.src = a.src;
          im.alt = a.name;
          w.append(im);
        } else {
          const s = document.createElement('span');
          s.className = 'file';
          s.textContent = a.name;
          w.append(s);
        }
      }
      d.append(w);
    }
    if (text) {
      const t = document.createElement('div');
      t.textContent = text;
      d.append(t);
    }
  } else {
    d.innerHTML = md(text, cursor);
  }
  if (ts) {
    const m = document.createElement('span');
    m.className = 'meta';
    m.textContent = hhmm(ts);
    d.append(m);
  }
}

function bubble(role, text, ts, cls = '', files = []) {
  const d = document.createElement('div');
  d.className = `msg ${role} ${cls}`.trim();
  fill(d, role, text, ts, false, files);
  log.append(d);
  log.scrollTop = log.scrollHeight;
  return d;
}

function empty() {
  const sub = models.length
    ? 'Escolha um modelo abaixo e digite sua primeira mensagem.'
    : 'Nenhum modelo instalado ainda — abra o Gerenciador de Modelos para baixar um.';
  log.innerHTML = `<div class="empty">
    <p class="empty-hello">Olá! Em que posso ajudar hoje?</p>
    <div class="empty-line"></div>
    <p class="empty-sub">${esc(sub)}</p>
  </div>`;
}

// ---- visão / anexos ----
async function vision(model) {
  if (!model) return false;
  if (model in visionCache) return visionCache[model];
  try {
    visionCache[model] = (await api('/api/capabilities?model=' + encodeURIComponent(model))).vision;
  } catch {
    return false;
  }
  return visionCache[model];
}

async function updateVision() {
  $('#vis').hidden = !(await vision(sel.value));
  renderChips();
}

function renderChips() {
  chips.innerHTML = '';
  atts.forEach((a, i) => {
    const c = document.createElement('div');
    const bad = a.kind === 'image' && visionCache[sel.value] === false;
    c.className = 'chip' + (bad ? ' warn' : '');
    if (bad) c.title = 'O modelo selecionado não aceita imagens';
    if (a.preview) {
      const im = document.createElement('img');
      im.src = a.preview;
      im.alt = '';
      c.append(im);
    }
    const n = document.createElement('span');
    n.textContent = a.name;
    c.append(n);
    const x = document.createElement('button');
    x.type = 'button';
    x.textContent = '✕';
    x.setAttribute('aria-label', 'Remover ' + a.name);
    x.onclick = () => { atts.splice(i, 1); renderChips(); };
    c.append(x);
    chips.append(c);
  });
}

const b64 = f => new Promise((ok, no) => {
  const r = new FileReader();
  r.onload = () => ok(r.result.split(',')[1]);
  r.onerror = no;
  r.readAsDataURL(f);
});

async function prepImage(f) {
  const bmp = await createImageBitmap(f);
  const k = Math.min(1, 1568 / Math.max(bmp.width, bmp.height));
  const c = document.createElement('canvas');
  c.width = Math.round(bmp.width * k);
  c.height = Math.round(bmp.height * k);
  const g = c.getContext('2d');
  g.fillStyle = '#fff';
  g.fillRect(0, 0, c.width, c.height);
  g.drawImage(bmp, 0, 0, c.width, c.height);
  const url = c.toDataURL('image/jpeg', 0.88);
  return { kind: 'image', name: f.name || 'imagem.jpg', mime: 'image/jpeg', data: url.split(',')[1], preview: url };
}

async function addFiles(files) {
  for (const f of files) {
    if (atts.length >= MAX) { note(`Máximo de ${MAX} anexos por mensagem.`); break; }
    try {
      if (f.type.startsWith('image/')) {
        if (!(await vision(sel.value))) {
          note(`O modelo ${sel.value} não aceita imagens (${f.name}). Escolha um modelo com visão.`);
          continue;
        }
        atts.push(await prepImage(f));
      } else {
        if (f.size > 8e6) { note(`${f.name} é grande demais (máx. 8 MB).`); continue; }
        atts.push({ kind: 'file', name: f.name, mime: f.type || 'application/octet-stream', data: await b64(f) });
      }
    } catch {
      note(`Não consegui ler ${f.name}.`);
    }
  }
  renderChips();
}

attachBtn.onclick = () => fileIn.click();
fileIn.onchange = () => { addFiles([...fileIn.files]); fileIn.value = ''; };
input.addEventListener('paste', e => {
  const fs = [...e.clipboardData.files];
  if (fs.length) {
    e.preventDefault();
    addFiles(fs);
    return;
  }
  e.preventDefault();
  const text = e.clipboardData.getData('text/plain');
  if (text) document.execCommand('insertText', false, text);
});
document.addEventListener('dragover', e => {
  if (e.dataTransfer?.types.includes('Files')) { e.preventDefault(); document.body.classList.add('drag'); }
});
document.addEventListener('dragleave', e => { if (!e.relatedTarget) document.body.classList.remove('drag'); });
document.addEventListener('drop', e => {
  if (e.dataTransfer?.files.length) {
    e.preventDefault();
    document.body.classList.remove('drag');
    addFiles([...e.dataTransfer.files]);
  }
});
sel.onchange = () => {
  updateVision();
  if (modelsModal.open) renderModelsUI();
};

// ---- status / conversas ----
async function refreshStatus() {
  const s = await api('/api/status');
  ollamaOk = !!s.ok;
  const el = $('#status');
  el.className = 'status ' + (s.ok ? 'ok' : 'bad');
  el.querySelector('span').textContent = s.ok
    ? `Ollama conectado · ${s.models.length} ${s.models.length === 1 ? 'modelo' : 'modelos'}`
    : 'Ollama indisponível';
  models = s.models;
  const keep = sel.value;
  sel.innerHTML = models.map(m => `<option value="${esc(m)}">${esc(m)}</option>`).join('') || '<option value="">nenhum modelo</option>';
  if (models.includes(keep)) sel.value = keep;
  updateVision();
  if (!convId && log.querySelector('.empty')) empty();
}

async function refreshList() {
  const list = await api('/api/conversations');
  $('#list').innerHTML = '';
  for (const c of list) {
    const d = document.createElement('div');
    d.className = 'item' + (c.id === convId ? ' on' : '');
    d.innerHTML = `<span>${esc(c.title)}</span><button type="button" aria-label="Apagar conversa" title="Apagar">✕</button>`;
    d.onclick = () => openConv(c.id);
    d.querySelector('button').onclick = async e => {
      e.stopPropagation();
      if (!confirm(`Apagar "${c.title}"?`)) return;
      await api(`/api/conversations/${c.id}`, { method: 'DELETE' });
      if (c.id === convId) {
        convId = null;
        $('#title').textContent = 'Nova conversa';
        empty();
      }
      refreshList();
    };
    $('#list').append(d);
  }
}

async function openConv(id) {
  const c = await api(`/api/conversations/${id}`);
  convId = id;
  document.body.classList.remove('open');
  $('#title').textContent = c.title;
  if (c.model && models.includes(c.model)) {
    sel.value = c.model;
    updateVision();
  }
  log.innerHTML = '';
  if (c.messages.length) {
    c.messages.forEach(m => bubble(
      m.role,
      m.content,
      m.created,
      '',
      (m.attachments || []).map(a => ({ name: a.name, kind: a.kind, src: a.file ? `/api/uploads/${a.file}` : null }))
    ));
  } else {
    empty();
  }
  refreshList();
}

function setBusy(b) {
  send.textContent = b ? 'PARAR' : 'ENVIAR';
  send.classList.toggle('busy', b);
  send.type = b ? 'button' : 'submit';
  send.onclick = b ? () => ctrl?.abort() : null;
  input.contentEditable = b ? 'false' : 'true';
  input.classList.toggle('disabled', b);
  attachBtn.disabled = b;
  if (!b) input.focus();
}

function editorToMarkdown(root) {
  function inlineMd(node) {
    if (node.nodeType === 3) return node.nodeValue.replace(/\u200B/g, '');
    if (node.nodeType !== 1) return '';
    const tag = node.tagName;
    if (tag === 'BR') return '\n';
    const inner = [...node.childNodes].map(inlineMd).join('');
    if (tag === 'STRONG' || tag === 'B') return `**${inner}**`;
    if (tag === 'EM' || tag === 'I') return `*${inner}*`;
    if (tag === 'CODE') return `\`${inner}\``;
    return inner;
  }
  const lines = [];
  for (const child of root.childNodes) {
    if (child.nodeType === 3) {
      const t = child.nodeValue.replace(/\u200B/g, '');
      if (t) lines.push(t);
      continue;
    }
    if (child.nodeType !== 1) continue;
    const tag = child.tagName;
    if (tag === 'H1') lines.push(`# ${inlineMd(child).trim()}`);
    else if (tag === 'H2') lines.push(`## ${inlineMd(child).trim()}`);
    else if (tag === 'H3') lines.push(`### ${inlineMd(child).trim()}`);
    else if (tag === 'BLOCKQUOTE') lines.push(inlineMd(child).split('\n').map(l => `> ${l}`).join('\n'));
    else if (tag === 'PRE') lines.push(`\`\`\`\n${child.textContent.replace(/\u200B/g, '')}\n\`\`\``);
    else if (tag === 'HR') lines.push('---');
    else if (tag === 'UL') {
      for (const li of child.querySelectorAll(':scope > li')) lines.push(`- ${inlineMd(li).trim()}`);
    } else if (tag === 'OL') {
      [...child.querySelectorAll(':scope > li')].forEach((li, i) => lines.push(`${i + 1}. ${inlineMd(li).trim()}`));
    } else {
      lines.push(inlineMd(child).replace(/\n$/, ''));
    }
  }
  return lines.join('\n').replace(/\n{3,}/g, '\n\n').trim();
}

function clearEditor() {
  input.innerHTML = '';
}

function setEditorText(text) {
  input.innerHTML = '';
  for (const line of text.split('\n')) {
    const p = document.createElement('p');
    p.textContent = line;
    if (!line) p.append(document.createElement('br'));
    input.append(p);
  }
}

function placeCaret(el, atEnd = true) {
  const selObj = window.getSelection();
  const range = document.createRange();
  range.selectNodeContents(el);
  range.collapse(!atEnd);
  selObj.removeAllRanges();
  selObj.addRange(range);
}

function currentBlock() {
  const selObj = window.getSelection();
  if (!selObj || !selObj.rangeCount) return null;
  let n = selObj.anchorNode;
  while (n && n !== input) {
    if (n.nodeType === 1 && n.parentNode === input) return n;
    if (n.nodeType === 1 && n.tagName === 'LI') return n;
    n = n.parentNode;
  }
  return null;
}

function tryBlockMarkdown() {
  const selObj = window.getSelection();
  if (!selObj || !selObj.isCollapsed) return false;
  let blk = currentBlock();
  if (!blk) {
    const an = selObj.anchorNode;
    if (an && an.nodeType === 3 && an.parentNode === input) {
      const off = selObj.anchorOffset;
      const p = document.createElement('p');
      const tn = document.createTextNode(an.nodeValue);
      p.append(tn);
      an.replaceWith(p);
      const r = document.createRange();
      r.setStart(tn, Math.min(off, tn.nodeValue.length));
      r.collapse(true);
      selObj.removeAllRanges();
      selObj.addRange(r);
      blk = p;
    } else return false;
  }
  if (blk.tagName === 'PRE' || blk.tagName === 'LI') return false;
  const txt = blk.textContent.replace(/\u200B/g, '').replace(/\u00A0/g, ' ');
  let tag = null, rest = '';
  if (/^###\s/.test(txt)) { tag = 'h3'; rest = txt.replace(/^###\s/, ''); }
  else if (/^##\s/.test(txt)) { tag = 'h2'; rest = txt.replace(/^##\s/, ''); }
  else if (/^#\s/.test(txt)) { tag = 'h1'; rest = txt.replace(/^#\s/, ''); }
  else if (/^>\s/.test(txt)) { tag = 'blockquote'; rest = txt.replace(/^>\s/, ''); }
  else if (/^[-*]\s/.test(txt)) { tag = 'ul'; rest = txt.replace(/^[-*]\s/, ''); }
  else if (/^1\.\s/.test(txt)) { tag = 'ol'; rest = txt.replace(/^1\.\s/, ''); }
  else if (/^```/.test(txt)) { tag = 'pre'; rest = txt.replace(/^```\s?/, ''); }
  else if (/^---$/.test(txt.trim())) {
    const hr = document.createElement('hr');
    const p = document.createElement('p');
    p.append(document.createElement('br'));
    blk.replaceWith(hr);
    hr.after(p);
    placeCaret(p, false);
    return true;
  }
  if (!tag) return false;

  if (tag === 'ul' || tag === 'ol') {
    const list = document.createElement(tag);
    const li = document.createElement('li');
    li.textContent = rest;
    if (!rest) li.append(document.createElement('br'));
    list.append(li);
    blk.replaceWith(list);
    placeCaret(li, true);
  } else if (tag === 'pre') {
    const pre = document.createElement('pre');
    const code = document.createElement('code');
    code.textContent = rest;
    if (!rest) code.append(document.createElement('br'));
    pre.append(code);
    blk.replaceWith(pre);
    placeCaret(code, true);
  } else {
    const el = document.createElement(tag);
    el.textContent = rest;
    if (!rest) el.append(document.createElement('br'));
    blk.replaceWith(el);
    placeCaret(el, true);
  }
  return true;
}

function tryInlineMarkdown() {
  const selObj = window.getSelection();
  if (!selObj || !selObj.isCollapsed) return;
  const node = selObj.anchorNode;
  if (!node || node.nodeType !== 3) return;
  if (node.parentElement && node.parentElement.closest('pre, code')) return;
  const off = selObj.anchorOffset;
  const before = node.nodeValue.slice(0, off);
  const after = node.nodeValue.slice(off);

  const patterns = [
    { re: /\*\*([^*\n]+)\*\*$/, tag: 'strong' },
    { re: /`([^`\n]+)`$/, tag: 'code' },
    { re: /(?:^|[^*])\*([^*\n]+)\*$/, tag: 'em', keepPrefix: true },
  ];
  for (const pat of patterns) {
    const m = before.match(pat.re);
    if (!m) continue;
    let startIdx = m.index;
    let prefix = '';
    if (pat.keepPrefix && m[0].length > m[1].length + 2) {
      prefix = m[0][0];
      startIdx += 1;
    }
    const lead = before.slice(0, startIdx);
    const frag = document.createDocumentFragment();
    if (lead) frag.append(document.createTextNode(lead));
    const el = document.createElement(pat.tag);
    el.textContent = m[1];
    frag.append(el);
    const tail = document.createTextNode('\u200B' + after);
    frag.append(tail);
    node.parentNode.replaceChild(frag, node);
    const r = document.createRange();
    r.setStart(tail, 1);
    r.collapse(true);
    selObj.removeAllRanges();
    selObj.addRange(r);
    return;
  }
}

$('#composer').onsubmit = async e => {
  e.preventDefault();
  const text = editorToMarkdown(input);
  if (!sel.value) {
    note('Nenhum modelo selecionado. Abra o Gerenciador de Modelos para baixar um.');
    return;
  }
  if (!text && !atts.length) return;
  if (atts.some(a => a.kind === 'image') && !(await vision(sel.value))) {
    note(`O modelo ${sel.value} não aceita imagens. Escolha um modelo com visão ou remova as imagens.`);
    renderChips();
    return;
  }
  if (!convId) {
    convId = (await api('/api/conversations', { method: 'POST', body: JSON.stringify({ model: sel.value }) })).id;
  }
  if (log.querySelector('.empty')) log.innerHTML = '';
  const sent = atts;
  atts = [];
  renderChips();
  clearEditor();
  const mine = bubble('user', text, Date.now() / 1000, '', sent.map(a => ({ name: a.name, kind: a.kind, src: a.preview })));
  const out = bubble('assistant', '', null);
  let acc = '';
  ctrl = new AbortController();
  setBusy(true);
  const paint = () => { fill(out, 'assistant', acc, null, true); log.scrollTop = log.scrollHeight; };
  paint();

  try {
    const r = await fetch(`/api/conversations/${convId}/chat`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      signal: ctrl.signal,
      body: JSON.stringify({ model: sel.value, content: text, attachments: sent.map(({ name, mime, data }) => ({ name, mime, data })) })
    });
    if (!r.ok) {
      let msg = await r.text();
      try { msg = JSON.parse(msg).detail || msg; } catch {}
      const er = new Error(msg);
      er.rejected = true;
      throw er;
    }
    const rd = r.body.getReader(), dec = new TextDecoder();
    let buf = '';
    for (;;) {
      const { done, value } = await rd.read();
      if (done) break;
      buf += dec.decode(value, { stream: true });
      const lines = buf.split('\n');
      buf = lines.pop();
      for (const l of lines.filter(Boolean)) {
        const j = JSON.parse(l);
        if (j.error) {
          out.classList.add('error');
          acc += (acc ? '\n\n' : '') + j.error;
        } else {
          acc += j.delta;
        }
        paint();
      }
    }
  } catch (err) {
    if (err.rejected) {
      mine.remove();
      out.remove();
      setEditorText(text);
      atts = sent;
      renderChips();
      note(err.message);
      setBusy(false);
      ctrl = null;
      return;
    }
    if (err.name !== 'AbortError') {
      out.classList.add('error');
      acc += (acc ? '\n\n' : '') + err.message;
    }
  }

  fill(out, 'assistant', acc || '(sem resposta)', Date.now() / 1000);
  setBusy(false);
  ctrl = null;
  const c = await api(`/api/conversations/${convId}`);
  $('#title').textContent = c.title;
  refreshList();
};

input.addEventListener('keydown', e => {
  const blk = currentBlock();
  if (e.key === 'Backspace' && blk && ['H1', 'H2', 'H3', 'BLOCKQUOTE', 'PRE', 'LI'].includes(blk.tagName)) {
    const clean = blk.textContent.replace(/\u200B/g, '');
    if (!clean) {
      e.preventDefault();
      const p = document.createElement('p');
      p.append(document.createElement('br'));
      if (blk.tagName === 'LI') {
        const list = blk.parentNode;
        list.after(p);
        blk.remove();
        if (!list.children.length) list.remove();
      } else {
        blk.replaceWith(p);
      }
      placeCaret(p, false);
      return;
    }
  }
  if (e.key === 'Enter' && e.shiftKey) {
    if (blk && blk.tagName === 'PRE') return;
    e.preventDefault();
    const selObj = window.getSelection();
    if (blk && blk.tagName === 'LI') {
      const clean = blk.textContent.replace(/\u200B/g, '').trim();
      if (!clean) {
        const p = document.createElement('p');
        p.append(document.createElement('br'));
        const list = blk.parentNode;
        list.after(p);
        blk.remove();
        if (!list.children.length) list.remove();
        placeCaret(p, false);
      } else {
        const li = document.createElement('li');
        li.append(document.createElement('br'));
        blk.after(li);
        placeCaret(li, false);
      }
      return;
    }
    const p = document.createElement('p');
    if (blk && selObj && selObj.rangeCount) {
      const range = selObj.getRangeAt(0);
      const tailRange = document.createRange();
      tailRange.setStart(range.endContainer, range.endOffset);
      tailRange.setEndAfter(blk.lastChild || blk);
      const frag = tailRange.extractContents();
      const movedText = frag.textContent.replace(/\u200B/g, '');
      if (movedText) {
        p.append(frag);
      } else {
        p.append(document.createElement('br'));
      }
      if (!blk.textContent.replace(/\u200B/g, '') && !blk.querySelector('br')) {
        blk.append(document.createElement('br'));
      }
      blk.after(p);
    } else {
      p.append(document.createElement('br'));
      input.append(p);
    }
    placeCaret(p, false);
    return;
  }
  if (e.key === 'Enter' && !e.shiftKey) {
    if (blk && blk.tagName === 'PRE') return;
    e.preventDefault();
    $('#composer').requestSubmit();
  }
});
input.addEventListener('input', () => {
  if (!tryBlockMarkdown()) tryInlineMarkdown();
  if (!input.textContent.replace(/\u200B/g, '') && !input.querySelector('hr, pre, blockquote, ul, ol, h1, h2, h3')) {
    input.innerHTML = '';
  }
});
log.addEventListener('click', async ev => {
  const b = ev.target.closest('.copy');
  if (!b) return;
  const text = b.closest('.code').querySelector('code').textContent;
  try { await navigator.clipboard.writeText(text); }
  catch {
    const t = document.createElement('textarea');
    t.value = text;
    document.body.append(t);
    t.select();
    document.execCommand('copy');
    t.remove();
  }
  b.textContent = 'Copiado';
  setTimeout(() => { b.textContent = 'Copiar'; }, 1500);
});

$('#new').onclick = () => {
  convId = null;
  $('#title').textContent = 'Nova conversa';
  empty();
  refreshList();
  document.body.classList.remove('open');
  input.focus();
};
$('#menu').onclick = () => document.body.classList.toggle('open');
$('#backdrop').onclick = () => document.body.classList.remove('open');

// ---- Gerenciador de Modelos ----
function isInstalled(name) {
  return models.includes(name) || (!name.includes(':') && models.includes(name + ':latest'));
}

function translatePullStatus(s) {
  if (!s) return 'Baixando…';
  if (s === 'pulling manifest') return 'Baixando manifesto…';
  if (s === 'verifying sha256 digest') return 'Verificando integridade…';
  if (s === 'writing manifest') return 'Finalizando…';
  if (s === 'success') return 'Modelo pronto!';
  if (s.startsWith('pulling ')) return 'Baixando camadas…';
  return s;
}

function renderModelsUI() {
  const sub = $('#mm-ollama');
  sub.textContent = ollamaOk
    ? `Ollama conectado · ${detailedModels.length} ${detailedModels.length === 1 ? 'modelo instalado' : 'modelos instalados'}`
    : 'Ollama indisponível — inicie o serviço para gerenciar modelos';
  sub.style.color = ollamaOk ? 'var(--mute)' : 'var(--err)';

  const presetsEl = $('#mm-presets');
  presetsEl.innerHTML = '';
  for (const p of PRESETS) {
    const card = document.createElement('div');
    card.className = 'preset';
    const done = isInstalled(p.name);
    card.innerHTML = `
      <div class="preset-top">
        <strong>${esc(p.name)}</strong>
        <span class="preset-size">${esc(p.size)}</span>
      </div>
      <div class="preset-desc">${esc(p.desc)}</div>
      <div class="preset-foot"></div>
    `;
    const foot = card.querySelector('.preset-foot');
    if (done) {
      const sp = document.createElement('span');
      sp.className = 'preset-done';
      sp.textContent = 'Instalado ✓';
      foot.append(sp);
    } else {
      const btn = document.createElement('button');
      btn.type = 'button';
      btn.className = 'btn-outline';
      btn.textContent = 'Baixar ↓';
      btn.disabled = pulling;
      btn.onclick = () => pullModel(p.name);
      foot.append(btn);
    }
    presetsEl.append(card);
  }

  const listEl = $('#mm-list');
  listEl.innerHTML = '';
  if (!detailedModels.length) {
    listEl.innerHTML = `<div class="mm-empty">${ollamaOk ? 'Nenhum modelo instalado ainda. Baixe um acima para começar.' : 'Não foi possível listar modelos (Ollama offline).'}</div>`;
    return;
  }

  for (const m of detailedModels) {
    const row = document.createElement('div');
    row.className = 'mm-item';
    const meta = [m.parameter_size, m.quantization_level, formatBytes(m.size)].filter(Boolean).join(' · ');
    const active = sel.value === m.name;
    row.innerHTML = `
      <div class="mm-item-info">
        <div class="mm-item-name">${esc(m.name)}</div>
        <div class="mm-meta">${esc(meta || formatBytes(m.size))}</div>
      </div>
      <div class="mm-item-actions"></div>
    `;
    const acts = row.querySelector('.mm-item-actions');

    const useBtn = document.createElement('button');
    useBtn.type = 'button';
    useBtn.className = active ? 'btn-green' : 'btn-outline';
    useBtn.textContent = active ? 'Em uso' : 'Selecionar';
    useBtn.onclick = () => {
      sel.value = m.name;
      updateVision();
      modelsModal.close();
      input.focus();
    };
    acts.append(useBtn);

    const rmBtn = document.createElement('button');
    rmBtn.type = 'button';
    rmBtn.className = 'btn-outline danger';
    rmBtn.textContent = 'Remover';
    rmBtn.onclick = () => removeModel(m.name, rmBtn);
    acts.append(rmBtn);

    listEl.append(row);
  }
}

async function refreshModelsDetail() {
  try {
    const data = await api('/api/models');
    ollamaOk = !!data.ok;
    detailedModels = data.models || [];
  } catch {
    detailedModels = [];
  }
  renderModelsUI();
}

function setPullProgress(visible, name = '', pct = 0, stat = '', bytes = '') {
  $('#pull-box').hidden = !visible;
  $('#mini-pull').hidden = !visible;
  if (!visible) return;
  $('#pull-name').textContent = name;
  $('#pull-stat').textContent = stat;
  $('#pull-bytes').textContent = bytes;
  $('#pull-fill').style.width = `${pct}%`;
  $('#mini-pull-text').textContent = `${name} · ${pct}%`;
  $('#mini-pull-fill').style.width = `${pct}%`;
}

async function pullModel(rawName) {
  const name = rawName.trim();
  if (!name || pulling) return;
  $('#pull-err').textContent = '';
  pulling = true;
  $('#pull-go').disabled = true;
  $('#pull-input').disabled = true;
  renderModelsUI();
  setPullProgress(true, name, 0, 'Conectando…', '');

  pullCtrl = new AbortController();
  let hadError = false;
  try {
    const r = await fetch('/api/models/pull', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      signal: pullCtrl.signal,
      body: JSON.stringify({ model: name })
    });
    if (!r.ok) {
      let msg = await r.text();
      try { msg = JSON.parse(msg).detail || msg; } catch {}
      throw new Error(msg || `Erro ${r.status}`);
    }

    const rd = r.body.getReader(), dec = new TextDecoder();
    let buf = '';
    for (;;) {
      const { done, value } = await rd.read();
      if (done) break;
      buf += dec.decode(value, { stream: true });
      const lines = buf.split('\n');
      buf = lines.pop();
      for (const l of lines.filter(Boolean)) {
        const j = JSON.parse(l);
        if (j.error) throw new Error(j.error);
        const total = j.total || 0, completed = j.completed || 0;
        const pct = total > 0 ? Math.min(100, Math.round((completed / total) * 100)) : (j.status === 'success' ? 100 : 0);
        const bytesText = total > 0 ? `${formatBytes(completed)} / ${formatBytes(total)} (${pct}%)` : '';
        setPullProgress(true, name, pct, translatePullStatus(j.status), bytesText);
      }
    }

    $('#pull-input').value = '';
    const hadNone = !sel.value;
    await refreshStatus();
    if (hadNone && models.length) {
      const match = models.find(m => m === name || m === name + ':latest') || models[0];
      sel.value = match;
      updateVision();
    }
    await refreshModelsDetail();
  } catch (err) {
    hadError = true;
    if (err.name === 'AbortError') {
      $('#pull-err').textContent = `Download de ${name} cancelado.`;
    } else {
      $('#pull-err').textContent = err.message || `Falha ao baixar ${name}.`;
    }
  } finally {
    pulling = false;
    pullCtrl = null;
    $('#pull-go').disabled = false;
    $('#pull-input').disabled = false;
    setPullProgress(false);
    renderModelsUI();
    if (!hadError) {
      note(`Modelo ${name} pronto para uso!`);
    }
  }
}

async function removeModel(name, btn) {
  if (!confirm(`Remover o modelo "${name}" do HD?`)) return;
  $('#pull-err').textContent = '';
  btn.disabled = true;
  try {
    await api('/api/models?model=' + encodeURIComponent(name), { method: 'DELETE' });
    delete visionCache[name];
    await refreshStatus();
    await refreshModelsDetail();
  } catch (err) {
    $('#pull-err').textContent = err.message || `Não foi possível remover ${name}.`;
    btn.disabled = false;
  }
}

$('#models-btn').onclick = async () => {
  document.body.classList.remove('open');
  $('#pull-err').textContent = '';
  modelsModal.showModal();
  await Promise.all([refreshStatus().catch(() => {}), refreshModelsDetail()]);
};
$('#mm-close').onclick = () => modelsModal.close();
modelsModal.addEventListener('click', e => {
  if (e.target === modelsModal) modelsModal.close();
});
$('#mm-refresh').onclick = () => Promise.all([refreshStatus().catch(() => {}), refreshModelsDetail()]);
$('#pull-form').onsubmit = e => {
  e.preventDefault();
  pullModel($('#pull-input').value);
};
$('#pull-cancel').onclick = () => pullCtrl?.abort();

(async () => {
  empty();
  await refreshStatus().catch(() => {});
  refreshList();
  setInterval(() => refreshStatus().catch(() => {}), 15000);
})();
