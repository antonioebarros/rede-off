(() => {
  // "/" foca a busca (fora de campos de texto)
  document.addEventListener("keydown", (e) => {
    if (e.key === "/" && !e.target.matches("input, select, textarea")) {
      e.preventDefault();
      document.querySelector(".search input")?.focus();
    }
  });

  // --- letreiro: hora, saudação e o que está passando ----------------------
  const track = document.getElementById("ticker");
  if (track) {
    const now = track.dataset.now || "";
    const pad = (n) => String(n).padStart(2, "0");
    const tz = track.dataset.tz || "";
    const clock = () => {
      const d = new Date();
      if (tz) {
        try {
          const parts = new Intl.DateTimeFormat("en-GB", {
            timeZone: tz, hour: "numeric", minute: "numeric", hourCycle: "h23",
          }).formatToParts(d);
          const get = (t) => Number(parts.find((p) => p.type === t).value);
          return { h: get("hour"), m: get("minute") };
        } catch (_) { /* fuso inválido: cai para o do navegador */ }
      }
      return { h: d.getHours(), m: d.getMinutes() };
    };
    const clockText = () => {
      const { h, m } = clock();
      const period = h < 6 ? "DA MADRUGADA" : h < 12 ? "DA MANHÃ" : h < 18 ? "DA TARDE" : "DA NOITE";
      return `AGORA ${h === 1 ? "É" : "SÃO"} ${pad(h)}:${pad(m)} ${period}`;
    };
    const helloText = () => {
      const { h } = clock();
      return h >= 6 && h < 12 ? "BOM DIA" : h >= 12 && h < 18 ? "BOA TARDE" : "BOA NOITE";
    };
    const part = (cls, text) => {
      const el = document.createElement("span");
      if (cls) el.className = cls;
      el.textContent = text;
      return el;
    };
    const group = () => {
      const g = document.createElement("span");
      g.className = "tick-group";
      g.appendChild(part("tick-hi", "TUBEE"));
      g.appendChild(part("tick-sep", "----"));
      g.appendChild(part("tick-clock", clockText()));
      g.appendChild(part("tick-sep", "----"));
      g.appendChild(part("tick-hello", helloText()));
      g.appendChild(part("tick-sep", "----"));
      g.appendChild(part("tick-hi", now ? `ASSISTINDO AGORA : ${now}` : "MINHA BIBLIOTECA DE VÍDEOS PESSOAL"));
      return g;
    };
    track.textContent = "";
    track.appendChild(group());
    track.appendChild(group());
    track.style.animationDuration = Math.max(20, track.firstChild.offsetWidth / 55) + "s";
    setInterval(() => {
      track.querySelectorAll(".tick-clock").forEach((el) => { el.textContent = clockText(); });
      track.querySelectorAll(".tick-hello").forEach((el) => { el.textContent = helloText(); });
    }, 20000);
  }

  // --- alternância Lista / Grade -------------------------------------------
  const videoLists = document.querySelectorAll(".js-video-list");
  const modeBtns = document.querySelectorAll(".mode-btn[data-view-mode]");
  const applyViewMode = (mode) => {
    const m = mode === "grid" ? "grid" : "list";
    videoLists.forEach((ul) => { ul.dataset.mode = m; });
    modeBtns.forEach((btn) => btn.classList.toggle("is-active", btn.dataset.viewMode === m));
  };
  if (videoLists.length && modeBtns.length) {
    applyViewMode(localStorage.getItem("tubee_web_view_mode") || "list");
    modeBtns.forEach((btn) => {
      btn.addEventListener("click", () => {
        const m = btn.dataset.viewMode || "list";
        localStorage.setItem("tubee_web_view_mode", m);
        applyViewMode(m);
      });
    });
  }

  // --- marcar / desmarcar vídeo como assistido ----------------------------
  document.addEventListener("click", async (e) => {
    const btn = e.target.closest("[data-watch-toggle]");
    if (!btn) return;
    const vid = btn.dataset.watchToggle;
    const isWatched = btn.dataset.watched === "1";
    btn.disabled = true;
    try {
      const resp = await fetch(isWatched ? `/api/progress/${vid}` : `/api/progress/${vid}/watched`, {
        method: isWatched ? "DELETE" : "POST",
        headers: isWatched ? {} : { "Content-Type": "application/json" },
        body: isWatched ? undefined : JSON.stringify({ duration: 0 }),
      });
      if (resp.ok) {
        const next = !isWatched;
        btn.dataset.watched = next ? "1" : "0";
        btn.classList.toggle("is-watched", next);
        btn.textContent = next ? "✓" : "○";
        btn.title = next ? "Desmarcar como assistido" : "Marcar como assistido";
        const li = btn.closest("li");
        if (li) {
          li.classList.toggle("is-watched", next);
          const bar = li.querySelector(".bar-line i");
          if (bar) bar.style.width = next ? "100%" : "0%";
          const seen = li.querySelector(".vmeta-seen");
          if (seen) seen.textContent = next ? "Assistido" : "";
        }
      }
    } finally {
      btn.disabled = false;
    }
  });

  // --- Hero Card: MediaInfo assíncrono + toggle ----------------------------
  const hero = document.querySelector(".hero-card[data-cat-id]");
  const miBody = document.querySelector(".js-mediainfo-body");
  const miToggle = document.getElementById("toggleMediaInfo");
  if (miBody && miToggle) {
    let miOpen = localStorage.getItem("tubee_web_mediainfo") !== "0";
    const syncMi = () => {
      miBody.hidden = !miOpen;
      miToggle.textContent = miOpen ? "Ocultar MediaInfo ▴" : "Ver MediaInfo ▾";
    };
    syncMi();
    miToggle.addEventListener("click", () => {
      miOpen = !miOpen;
      localStorage.setItem("tubee_web_mediainfo", miOpen ? "1" : "0");
      syncMi();
    });
  }

  const fmtDurShort = (sec) => {
    const t = Math.round(sec || 0);
    if (t <= 0) return "";
    const h = Math.floor(t / 3600);
    const m = Math.floor((t % 3600) / 60);
    const s = t % 60;
    const p = (n) => String(n).padStart(2, "0");
    return h > 0 ? `${h}:${p(m)}:${p(s)}` : `${p(m)}:${p(s)}`;
  };
  const fmtDurLong = (sec) => {
    const t = Math.round(sec || 0);
    if (t <= 0) return "";
    const h = Math.floor(t / 3600);
    const m = Math.floor((t % 3600) / 60);
    const s = t % 60;
    if (h > 0) return m ? `${h}h ${String(m).padStart(2, "0")}min` : `${h}h`;
    if (m > 0) return s ? `${m} min ${String(s).padStart(2, "0")} s` : `${m} min`;
    return `${s} s`;
  };
  const FLAGS = { pt: "🇧🇷", en: "🇺🇸", ja: "🇯🇵", es: "🇪🇸", fr: "🇫🇷", de: "🇩🇪", it: "🇮🇹", ko: "🇰🇷", zh: "🇨🇳", ru: "🇷🇺" };
  const esc = (s) => String(s || "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", "\"": "&quot;", "'": "&#39;" }[c]));

  if (hero && miBody) {
    const catId = hero.dataset.catId;
    fetch(`/api/c/${encodeURIComponent(catId)}/mediainfo`)
      .then((r) => (r.ok ? r.json() : null))
      .then((data) => {
        if (!data) return;
        const durEl = hero.querySelector(".js-hero-dur");
        const isCourse = hero.dataset.mediaType === "curso";
        const durVal = (isCourse && data.total_duration) ? data.total_duration : data.avg_duration;
        const durStr = fmtDurLong(durVal);
        if (durEl && durStr) durEl.textContent = ` · ${(isCourse && data.total_duration ? "TOTAL " : "") + durStr.toUpperCase()}`;

        const pillsBox = hero.querySelector(".js-hero-pills");
        if (pillsBox) {
          const v = data.video || {};
          const a0 = (data.audio || [])[0];
          const addPill = (txt) => {
            if (!txt) return;
            const sp = document.createElement("span");
            sp.className = "pill";
            sp.textContent = txt;
            pillsBox.appendChild(sp);
          };
          addPill(v.resolution_tag);
          addPill(v.codec_label);
          if (v.bit_depth >= 10) addPill(`${v.bit_depth}-bit`);
          if (a0) addPill(a0.codec_label);
          addPill(data.container);
        }

        const briefs = data.videos_brief || {};
        Object.entries(briefs).forEach(([vid, info]) => {
          const li = document.querySelector(`li[data-video-id="${vid}"]`);
          if (!li) return;
          const durSpan = li.querySelector(".vthumb-dur");
          if (durSpan && info.duration) durSpan.textContent = fmtDurShort(info.duration);
          const resSpan = li.querySelector(".vmeta-res");
          if (resSpan && info.resolution_tag) resSpan.textContent = info.resolution_tag;
        });

        if (!data.has_info) {
          miBody.innerHTML = '<p class="mi-loading">Sem vídeos analisáveis nesta pasta.</p>';
          return;
        }
        const v = data.video || {};
        const vParts = [];
        if (v.codec_label) vParts.push(v.profile ? `${v.codec_label} (${v.profile})` : v.codec_label);
        if (v.width && v.height) vParts.push(`${v.width}×${v.height}`);
        if (v.aspect_ratio) vParts.push(v.aspect_ratio);
        if (v.fps) vParts.push(`${v.fps} FPS`);
        if (v.bit_depth) vParts.push(`${v.bit_depth} bits`);
        if (v.bitrate_kbps) vParts.push(v.bitrate_kbps >= 1000 ? `${(v.bitrate_kbps / 1000).toFixed(1)} Mb/s` : `${v.bitrate_kbps} kb/s`);

        const audioHtml = (data.audio || []).length
          ? data.audio.slice(0, 4).map((tr) => {
              const flag = FLAGS[tr.lang] || "🔊";
              const title = tr.title && tr.title.toLowerCase() !== (tr.lang_label || "").toLowerCase() ? ` · ${esc(tr.title)}` : "";
              const def = tr.default ? '<span class="mi-tag">PADRÃO</span>' : "";
              const sub = [tr.codec_label, tr.channels_label, tr.bitrate_kbps ? `${tr.bitrate_kbps} kb/s` : ""].filter(Boolean).join(" · ");
              return `<p>${flag} <strong>${esc(tr.lang_label || "Áudio")}${title}</strong>${def}</p><p class="mi-sub">${esc(sub)}</p>`;
            }).join("")
          : '<p class="mi-sub">Sem faixa de áudio detectada</p>';

        const subsHtml = (data.subtitles || []).length
          ? `<div class="mi-chips">${data.subtitles.slice(0, 10).map((st) => {
              const flag = FLAGS[st.lang] || "💬";
              const extra = st.forced ? " · FORÇADA" : (st.external ? " · EXTERNA" : "");
              return `<span class="pill">${flag} ${esc(st.lang_label || "Legenda")}${extra}</span>`;
            }).join("")}</div>`
          : '<p class="mi-sub">Nenhuma legenda</p>';

        miBody.innerHTML = `
          <div class="mi-cols">
            <div class="mi-col"><h4>VÍDEO</h4><p>${esc(vParts.join(" · ") || "—")}</p></div>
            <div class="mi-col"><h4>ÁUDIO ${(data.audio || []).length} ${(data.audio || []).length === 1 ? "FAIXA" : "FAIXAS"}</h4>${audioHtml}</div>
            <div class="mi-col"><h4>LEGENDAS ${(data.subtitles || []).length}</h4>${subsHtml}</div>
          </div>`;
      })
      .catch(() => {
        miBody.innerHTML = '<p class="mi-loading">Não foi possível carregar o MediaInfo.</p>';
      });
  }

  // --- Modal de edição de metadados e upload de grid/banner ----------------
  const dlg = document.getElementById("metaDialog");
  const openBtn = document.getElementById("openMetaEditor");
  const closeBtn = document.getElementById("closeMetaEditor");
  const cancelBtn = document.getElementById("cancelMetaEditor");
  const metaForm = document.getElementById("metaForm");
  const metaErr = document.getElementById("metaError");
  if (dlg && openBtn && metaForm) {
    const catId = dlg.dataset.catId;
    let artChanged = false;
    const showErr = (msg) => {
      if (!metaErr) return;
      metaErr.textContent = msg;
      metaErr.hidden = !msg;
    };
    openBtn.addEventListener("click", () => { showErr(""); dlg.showModal(); });
    [closeBtn, cancelBtn].forEach((b) => b?.addEventListener("click", () => {
      dlg.close();
      if (artChanged) location.reload();
    }));

    dlg.querySelectorAll("[data-art-upload]").forEach((inp) => {
      inp.addEventListener("change", async () => {
        const file = inp.files?.[0];
        if (!file) return;
        showErr("");
        const kind = inp.dataset.artUpload;
        const resp = await fetch(`/api/c/${encodeURIComponent(catId)}/art/${kind}`, {
          method: "PUT",
          headers: { "Content-Type": "application/octet-stream" },
          body: file,
        });
        if (!resp.ok) {
          const payload = await resp.json().catch(() => ({}));
          showErr(payload.detail || "Falha ao enviar imagem.");
          return;
        }
        const res = await resp.json();
        artChanged = true;
        const box = document.getElementById(kind === "grid" ? "previewGrid" : "previewBanner");
        if (box && res.url) box.innerHTML = `<img src="${res.url}&t=${Date.now()}" alt="">`;
        const delBtn = dlg.querySelector(`[data-art-delete="${kind}"]`);
        if (delBtn) delBtn.hidden = false;
      });
    });

    dlg.querySelectorAll("[data-art-delete]").forEach((btn) => {
      btn.addEventListener("click", async () => {
        const kind = btn.dataset.artDelete;
        const resp = await fetch(`/api/c/${encodeURIComponent(catId)}/art/${kind}`, { method: "DELETE" });
        if (!resp.ok) return;
        const res = await resp.json();
        artChanged = true;
        btn.hidden = true;
        const box = document.getElementById(kind === "grid" ? "previewGrid" : "previewBanner");
        if (box) {
          box.innerHTML = res.url ? `<img src="${res.url}" alt="">` : `<span>Sem ${kind === "grid" ? "capa" : "banner"}</span>`;
        }
      });
    });

    metaForm.addEventListener("submit", async (e) => {
      e.preventDefault();
      showErr("");
      const fd = new FormData(metaForm);
      const ratingRaw = String(fd.get("rating") || "").trim();
      const body = {
        display_title: String(fd.get("display_title") || "").trim(),
        media_type: String(fd.get("media_type") || "").trim(),
        year: String(fd.get("year") || "").trim(),
        creator: String(fd.get("creator") || "").trim(),
        genres: String(fd.get("genres") || "").trim(),
        status: String(fd.get("status") || "").trim(),
        rating: ratingRaw === "" ? null : Number(ratingRaw),
        synopsis: String(fd.get("synopsis") || "").trim(),
      };
      const resp = await fetch(`/api/c/${encodeURIComponent(catId)}/meta`, {
        method: "PUT",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(body),
      });
      if (!resp.ok) {
        const payload = await resp.json().catch(() => ({}));
        showErr(payload.detail || "Não foi possível salvar.");
        return;
      }
      dlg.close();
      location.reload();
    });
  }
})();
