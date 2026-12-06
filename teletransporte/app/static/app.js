(function () {
  const $ = (s) => document.querySelector(s);
  const $$ = (s) => document.querySelectorAll(s);

  // Elementos
  const tabArquivosBtn = $('#tabArquivosBtn');
  const tabTextoBtn = $('#tabTextoBtn');
  const tabArquivos = $('#tabArquivos');
  const tabTexto = $('#tabTexto');

  const dropzone = $('#dropzone');
  const fileInput = $('#fileInput');
  const checkHigienizar = $('#checkHigienizar');
  const progressWrap = $('#progressWrap');
  const progressBar = $('#progressBar');
  const progressPercent = $('#progressPercent');
  const progressText = $('#progressText');
  const fileList = $('#fileList');
  const btnLimparArquivos = $('#btnLimparArquivos');

  const textoInput = $('#textoInput');
  const btnEnviarTexto = $('#btnEnviarTexto');
  const textList = $('#textList');
  const btnLimparTextos = $('#btnLimparTextos');

  const countArquivos = $('#countArquivos');
  const countTextos = $('#countTextos');
  const toast = $('#toast');

  let toastTimer = null;
  function showToast(msg) {
    toast.textContent = msg;
    toast.classList.add('show');
    clearTimeout(toastTimer);
    toastTimer = setTimeout(() => toast.classList.remove('show'), 2500);
  }

  // --- Abas ---
  function switchTab(tabId) {
    $$('.tab-btn').forEach((b) => {
      const active = b.dataset.tab === tabId;
      b.classList.toggle('active', active);
      b.setAttribute('aria-selected', active);
    });
    $$('.tab-content').forEach((c) => {
      c.classList.toggle('active', c.id === tabId);
    });
  }

  tabArquivosBtn.onclick = () => switchTab('tabArquivos');
  tabTextoBtn.onclick = () => switchTab('tabTexto');

  // --- Upload de Arquivos ---
  dropzone.onclick = () => fileInput.click();

  ['dragenter', 'dragover'].forEach((ev) => {
    dropzone.addEventListener(ev, (e) => {
      e.preventDefault();
      dropzone.classList.add('dragover');
    });
  });

  ['dragleave', 'drop'].forEach((ev) => {
    dropzone.addEventListener(ev, (e) => {
      e.preventDefault();
      dropzone.classList.remove('dragover');
    });
  });

  dropzone.addEventListener('drop', (e) => {
    if (e.dataTransfer.files && e.dataTransfer.files.length) {
      uploadFiles(e.dataTransfer.files);
    }
  });

  fileInput.onchange = () => {
    if (fileInput.files && fileInput.files.length) {
      uploadFiles(fileInput.files);
    }
  };

  function uploadFiles(files) {
    if (!files.length) return;
    const formData = new FormData();
    for (let i = 0; i < files.length; i++) {
      formData.append('arquivos', files[i]);
    }
    formData.append('higienizar', checkHigienizar.checked ? 'true' : 'false');

    progressWrap.classList.add('active');
    progressBar.style.width = '0%';
    progressPercent.textContent = '0%';
    progressText.textContent = `Teletransportando ${files.length} arquivo(s)...`;

    const xhr = new XMLHttpRequest();
    xhr.open('POST', '/api/upload');

    xhr.upload.onprogress = (e) => {
      if (e.lengthComputable) {
        const pct = Math.round((e.loaded / e.total) * 100);
        progressBar.style.width = pct + '%';
        progressPercent.textContent = pct + '%';
      }
    };

    xhr.onload = () => {
      progressWrap.classList.remove('active');
      fileInput.value = '';
      if (xhr.status >= 200 && xhr.status < 300) {
        showToast('Arquivos transferidos com sucesso! ⚡');
        carregarArquivos();
      } else {
        alert('Falha ao enviar arquivo.');
      }
    };

    xhr.onerror = () => {
      progressWrap.classList.remove('active');
      fileInput.value = '';
      alert('Erro na conexão ao enviar.');
    };

    xhr.send(formData);
  }

  function getFileIcon(ext) {
    const map = {
      pdf: '📄',
      doc: '📝',
      docx: '📝',
      txt: '📄',
      zip: '📦',
      rar: '📦',
      '7z': '📦',
      tar: '📦',
      gz: '📦',
      mp3: '🎵',
      flac: '🎵',
      m4a: '🎵',
      wav: '🎵',
      mp4: '🎬',
      mkv: '🎬',
      mov: '🎬',
      webm: '🎬',
      apk: '📱',
      sh: '⚙️',
      py: '🐍',
      json: '📋'
    };
    return map[ext] || '📁';
  }

  // --- Listar Arquivos ---
  async function carregarArquivos() {
    try {
      const res = await fetch('/api/arquivos');
      const data = await res.json();
      const files = data.arquivos || [];
      countArquivos.textContent = files.length;

      if (!files.length) {
        fileList.innerHTML = '<div class="empty-state">Nenhum arquivo transferido ainda. Arraste ou selecione acima!</div>';
        return;
      }

      fileList.innerHTML = files.map((f) => {
        const thumbHtml = f.e_imagem
          ? `<img src="/api/preview/${encodeURIComponent(f.nome)}" alt="" loading="lazy">`
          : getFileIcon(f.extensao);

        return `
          <div class="file-card">
            <div class="file-info">
              <div class="file-thumb">${thumbHtml}</div>
              <div class="file-details">
                <div class="file-name" title="${f.nome}">${f.nome}</div>
                <div class="file-meta">${f.tamanho_formatado} · ${f.data_formatada}</div>
              </div>
            </div>
            <div class="file-actions">
              <a class="btn-action pri" href="/api/download/${encodeURIComponent(f.nome)}" download>
                <svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M21 15v4a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2v-4"/><polyline points="7 10 12 15 17 10"/><line x1="12" y1="15" x2="12" y2="3"/></svg>
                Baixar
              </a>
              <button class="btn-action danger" onclick="window.excluirArquivo('${encodeURIComponent(f.nome)}')">
                <svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><polyline points="3 6 5 6 21 6"/><path d="M19 6v14a2 2 0 0 1-2 2H7a2 2 0 0 1-2-2V6m3 0V4a2 2 0 0 1 2-2h4a2 2 0 0 1 2 2v2"/></svg>
              </button>
            </div>
          </div>
        `;
      }).join('');
    } catch (err) {
      console.error(err);
    }
  }

  window.excluirArquivo = async (nome) => {
    if (!confirm('Deseja excluir este arquivo?')) return;
    try {
      const res = await fetch(`/api/arquivos/${nome}`, { method: 'DELETE' });
      if (res.ok) {
        showToast('Arquivo excluído');
        carregarArquivos();
      }
    } catch (err) {
      console.error(err);
    }
  };

  btnLimparArquivos.onclick = async () => {
    if (!confirm('Tem certeza que deseja apagar todos os arquivos recebidos?')) return;
    try {
      const res = await fetch('/api/arquivos/limpar', { method: 'POST' });
      if (res.ok) {
        showToast('Todos os arquivos foram apagados');
        carregarArquivos();
      }
    } catch (err) {
      console.error(err);
    }
  };

  // --- Texto / Recortes ---
  async function carregarTextos() {
    try {
      const res = await fetch('/api/textos');
      const data = await res.json();
      const textos = data.textos || [];
      countTextos.textContent = textos.length;

      if (!textos.length) {
        textList.innerHTML = '<div class="empty-state">Nenhum recorte enviado ainda.</div>';
        return;
      }

      textList.innerHTML = textos.map((t) => {
        const linkBtn = t.e_link
          ? `<a class="btn-action" href="${t.conteudo}" target="_blank" rel="noopener">Abrir Link</a>`
          : '';

        return `
          <div class="text-card">
            <div class="text-body">${escapeHtml(t.conteudo)}</div>
            <div class="text-card-foot">
              <span>${t.criado_em}</span>
              <div class="text-card-actions">
                ${linkBtn}
                <button class="btn-action pri" onclick="window.copiarTexto(${t.id})">
                  <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><rect x="9" y="9" width="13" height="13" rx="2" ry="2"/><path d="M5 15H4a2 2 0 0 1-2-2V4a2 2 0 0 1 2-2h9a2 2 0 0 1 2 2v1"/></svg>
                  Copiar
                </button>
                <button class="btn-action danger" onclick="window.excluirTexto(${t.id})">
                  <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><line x1="18" y1="6" x2="6" y2="18"/><line x1="6" y1="6" x2="18" y2="18"/></svg>
                </button>
              </div>
            </div>
          </div>
        `;
      }).join('');
    } catch (err) {
      console.error(err);
    }
  }

  let textCache = {};
  async function enviarTexto() {
    const txt = textoInput.value.trim();
    if (!txt) return;

    btnEnviarTexto.disabled = true;
    try {
      const res = await fetch('/api/textos', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ conteudo: txt })
      });
      if (res.ok) {
        textoInput.value = '';
        showToast('Texto teletransportado! ⚡');
        carregarTextos();
      }
    } catch (err) {
      console.error(err);
    } finally {
      btnEnviarTexto.disabled = false;
    }
  }

  btnEnviarTexto.onclick = enviarTexto;
  textoInput.addEventListener('keydown', (e) => {
    if ((e.ctrlKey || e.metaKey) && e.key === 'Enter') {
      e.preventDefault();
      enviarTexto();
    }
  });

  window.copiarTexto = async (id) => {
    const card = $(`button[onclick="window.copiarTexto(${id})"]`).closest('.text-card');
    const txt = card.querySelector('.text-body').innerText;
    try {
      await navigator.clipboard.writeText(txt);
      showToast('Copiado para a área de transferência! ✓');
    } catch {
      // Fallback
      const ta = document.createElement('textarea');
      ta.value = txt;
      document.body.appendChild(ta);
      ta.select();
      document.execCommand('copy');
      document.body.removeChild(ta);
      showToast('Copiado para a área de transferência! ✓');
    }
  };

  window.excluirTexto = async (id) => {
    try {
      const res = await fetch(`/api/textos/${id}`, { method: 'DELETE' });
      if (res.ok) {
        showToast('Recorte removido');
        carregarTextos();
      }
    } catch (err) {
      console.error(err);
    }
  };

  btnLimparTextos.onclick = async () => {
    if (!confirm('Deseja limpar todo o histórico de textos?')) return;
    try {
      const res = await fetch('/api/textos/limpar', { method: 'POST' });
      if (res.ok) {
        showToast('Histórico limpo');
        carregarTextos();
      }
    } catch (err) {
      console.error(err);
    }
  };

  function escapeHtml(text) {
    const div = document.createElement('div');
    div.textContent = text;
    return div.innerHTML;
  }

  // --- Inicialização e Atualização Automática ---
  carregarArquivos();
  carregarTextos();

  // Atualiza periodicamente para receber itens enviados pelo outro aparelho
  setInterval(() => {
    carregarArquivos();
    carregarTextos();
  }, 4000);

  window.addEventListener('focus', () => {
    carregarArquivos();
    carregarTextos();
  });
})();
