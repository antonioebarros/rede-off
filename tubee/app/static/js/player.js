(() => {
  const root = document.getElementById("player");
  const id = root.dataset.videoId;
  const nextId = root.dataset.next;
  const $ = (sel) => document.getElementById(sel);
  const video = $("video"), frame = $("frame"), notice = $("notice");
  const seek = $("seek"), volume = $("volume");
  let seeking = false, lastSave = 0;
  let autoplay = new URLSearchParams(location.search).get("play") === "1";

  const fmt = (s) => {
    s = Math.max(0, Math.floor(s || 0));
    const h = Math.floor(s / 3600), m = Math.floor((s % 3600) / 60), sec = s % 60;
    const mm = h ? String(m).padStart(2, "0") : m;
    return (h ? h + ":" : "") + mm + ":" + String(sec).padStart(2, "0");
  };
  // preenche a parte "já percorrida" das barras deslizantes (posição e volume)
  const paint = (el) => el.style.setProperty("--p", (el.value / (parseFloat(el.max) || 1)) * 100 + "%");
  const showNotice = (msg) => { notice.textContent = msg; notice.hidden = false; };

  function syncVideoAspect() {
    const { videoWidth: width, videoHeight: height } = video;
    const portrait = width > 0 && width < height;
    frame.classList.toggle("is-portrait", portrait);
    if (portrait) frame.style.setProperty("--video-aspect", width / height);
    else frame.style.removeProperty("--video-aspect");
  }
  for (const event of ["loadedmetadata", "resize", "emptied"]) {
    video.addEventListener(event, syncVideoAspect);
  }

  // --- carregar o vídeo (MKV pode precisar de remux antes) ------------------
  function load() {
    notice.hidden = true;
    video.src = `/media/${id}`;
    video.addEventListener("loadedmetadata", () => {
      const start = parseFloat(root.dataset.start) || 0;
      if (start > 5 && start < video.duration - 5) video.currentTime = start;
    }, { once: true });
    if (autoplay) {  // veio do fim do vídeo anterior; se o navegador bloquear, é só tocar em ▶
      autoplay = false;
      history.replaceState(null, "", location.pathname); // F5 não reinicia sozinho
      const started = video.play();
      if (started && started.catch) started.catch(() => {});
    }
  }
  function waitUntilReady() {
    showNotice("Preparando o vídeo (convertendo MKV para MP4)…");
    const timer = setInterval(async () => {
      let state;
      try { ({ state } = await (await fetch(`/api/status/${id}`)).json()); }
      catch (e) { return; /* servidor reiniciando ou sem rede: tenta de novo daqui a 2 s */ }
      if (state === "ready") { clearInterval(timer); load(); }
      else if (state === "unsupported") { clearInterval(timer); showNotice("Formato ainda não suportado pelo Tubee."); }
    }, 2000);
  }
  const state = root.dataset.state;
  if (state === "ready") load();
  else if (state === "preparing") waitUntilReady();
  else showNotice("Formato ainda não suportado pelo Tubee.");

  // --- controles ------------------------------------------------------------
  const toggle = () => {
    if (video.paused) {
      const started = video.play();
      if (started && started.catch) started.catch(() => { /* o navegador bloqueou: o usuário toca de novo */ });
    } else {
      video.pause();
    }
  };
  const skip = (sec) => {
    video.currentTime = Math.min(Math.max(video.currentTime + sec, 0), video.duration || Infinity);
  };
  const toggleFull = () => {
    const current = document.fullscreenElement || document.webkitFullscreenElement;
    if (current) return (document.exitFullscreen || document.webkitExitFullscreen).call(document);
    const request = frame.requestFullscreen || frame.webkitRequestFullscreen;
    if (request) return request.call(frame);
    if (video.webkitEnterFullscreen) video.webkitEnterFullscreen(); // iPhone: só o <video> vai a tela cheia
  };

  $("btn-play").onclick = $("bigplay").onclick = toggle;

  // --- controles que se escondem (tela cheia) -------------------------------
  // Em tela cheia os controles ficam sobre o vídeo e somem sozinhos enquanto toca.
  const HIDE_CONTROLS_MS = 3000;          // tempo parado até esconder
  const TAP_WAKES_CONTROLS_FIRST = true;  // controles escondidos: o 1º toque só os mostra (não pausa)
  const controls = document.querySelector(".controls");
  let hideTimer = null, lastTouch = 0;
  const isFull = () => frame.classList.contains("is-full");
  const controlsHidden = () => frame.classList.contains("hide-controls");

  function showControls() {
    frame.classList.remove("hide-controls");
    clearTimeout(hideTimer);
    if (isFull() && !video.paused) {
      hideTimer = setTimeout(() => {
        controls.classList.remove("more-open");
        frame.classList.add("hide-controls");
      }, HIDE_CONTROLS_MS);
    }
  }
  const onFullChange = () => {
    frame.classList.toggle("is-full", !!(document.fullscreenElement || document.webkitFullscreenElement));
    showControls();
  };
  document.addEventListener("fullscreenchange", onFullChange);
  document.addEventListener("webkitfullscreenchange", onFullChange);
  video.addEventListener("play", showControls);
  video.addEventListener("pause", showControls);
  frame.addEventListener("mousemove", () => { if (Date.now() - lastTouch > 1000) showControls(); });
  controls.addEventListener("touchstart", showControls, { passive: true });
  seek.addEventListener("input", showControls);
  document.addEventListener("keydown", showControls);

  // Menu "⋮" (velocidade e legendas) na barra compacta do celular
  $("btn-more").onclick = () => { controls.classList.toggle("more-open"); showControls(); };
  document.addEventListener("click", (e) => {
    if (!e.target.closest(".more") && e.target.id !== "btn-more") controls.classList.remove("more-open");
  });

  // --- toques na tela (celular) ---------------------------------------------
  // 1 toque: play/pause · 2 toques nas laterais: pula ±N segundos · 2 toques no meio: tela cheia.
  // Depois de um duplo toque, toques seguidos na mesma lateral continuam pulando (+10, +20, +30...).
  const TAP_SKIP_SECONDS = 10;  // troque para 15 se preferir
  const DOUBLE_TAP_MS = 280;    // intervalo máximo entre os dois toques de um duplo toque
  const CHAIN_MS = 700;         // depois de pular, toques simples seguidos continuam pulando
  let tapTimer = null, chainUntil = 0, chainTotal = 0, fxTimer = null;
  const tapfx = $("tapfx");

  document.addEventListener("touchstart", () => { lastTouch = Date.now(); }, { passive: true, capture: true });

  const zoneAt = (x) => {
    const box = video.getBoundingClientRect();
    const rel = (x - box.left) / box.width;
    return rel < 0.35 ? "left" : rel > 0.65 ? "right" : "center";
  };

  function tapSkip(zone) {
    const delta = zone === "left" ? -TAP_SKIP_SECONDS : TAP_SKIP_SECONDS;
    skip(delta);
    showControls();
    const now = Date.now();
    const sameWay = now < chainUntil && Math.sign(chainTotal) === Math.sign(delta);
    chainTotal = sameWay ? chainTotal + delta : delta;
    chainUntil = now + CHAIN_MS;
    // feedback: um clarão na lateral com o total acumulado
    const label = (chainTotal > 0 ? "+" : "−") + Math.abs(chainTotal) + " s";
    tapfx.textContent = zone === "left" ? "⟲ " + label : label + " ⟳";
    tapfx.className = "tapfx " + zone + " show";
    clearTimeout(fxTimer);
    fxTimer = setTimeout(() => { tapfx.className = "tapfx " + zone; }, CHAIN_MS);
  }

  function singleTap() {
    if (TAP_WAKES_CONTROLS_FIRST && isFull() && controlsHidden()) { showControls(); return; }
    toggle();
  }

  video.addEventListener("click", (e) => {
    if (Date.now() - holdEndedAt < 500) return;              // o dedo acabou de soltar um "segurar"
    if (Date.now() - lastTouch > 1000) { toggle(); return; } // mouse: clique simples, como sempre
    const zone = zoneAt(e.clientX);
    if (zone !== "center" && Date.now() < chainUntil) { tapSkip(zone); return; } // sequência de pulos
    if (tapTimer) {                                          // segundo toque do duplo toque
      clearTimeout(tapTimer);
      tapTimer = null;
      if (zone === "center") toggleFull(); else tapSkip(zone);
      return;
    }
    tapTimer = setTimeout(() => { tapTimer = null; singleTap(); }, DOUBLE_TAP_MS); // espera ver se vem o 2º toque
  });

  // --- segurar para acelerar ------------------------------------------------
  // Dedo parado sobre o vídeo por HOLD_MS acelera para HOLD_RATE×; ao soltar, volta ao normal.
  const HOLD_MS = 450;
  const HOLD_RATE = 2;
  const holdfx = $("holdfx");
  let holdTimer = null, holding = false, rateBefore = 1, holdEndedAt = 0, holdX = 0, holdY = 0;

  function startHold() {
    if (video.paused) return;
    holding = true;
    rateBefore = video.playbackRate;
    video.playbackRate = HOLD_RATE;
    holdfx.hidden = false;
    if (navigator.vibrate) navigator.vibrate(15);
  }
  function endHold() {
    clearTimeout(holdTimer);
    if (!holding) return;
    holding = false;
    holdEndedAt = Date.now();
    video.playbackRate = rateBefore;
    holdfx.hidden = true;
  }
  video.addEventListener("touchstart", (e) => {
    if (e.touches.length !== 1) { endHold(); return; }
    holdX = e.touches[0].clientX;
    holdY = e.touches[0].clientY;
    holdTimer = setTimeout(startHold, HOLD_MS);
  }, { passive: true });
  video.addEventListener("touchmove", (e) => {
    const t = e.touches[0];
    if (!holding && Math.hypot(t.clientX - holdX, t.clientY - holdY) > 12) clearTimeout(holdTimer); // arrastou: não é "segurar"
  }, { passive: true });
  ["touchend", "touchcancel"].forEach((name) => video.addEventListener(name, endHold, { passive: true }));
  video.addEventListener("contextmenu", (e) => e.preventDefault()); // sem menu "salvar vídeo" no toque longo
  $("btn-back").onclick = () => skip(-10);
  $("btn-fwd").onclick = () => skip(10);
  $("btn-full").onclick = toggleFull;
  $("btn-mute").onclick = () => { video.muted = !video.muted; };
  $("speed").onchange = (e) => { video.playbackRate = parseFloat(e.target.value); };
  volume.oninput = () => { video.volume = parseFloat(volume.value); video.muted = false; paint(volume); };

  seek.oninput = () => { seeking = true; paint(seek); if (video.duration) video.currentTime = (seek.value / 1000) * video.duration; };
  seek.onchange = () => { seeking = false; seek.blur(); };

  // --- reproduzir em app externo (Android) ----------------------------------
  const appBox = $("appplay");
  if (appBox && /Android/i.test(navigator.userAgent)) appBox.hidden = false;
  $("btn-app").addEventListener("click", () => video.pause());
  const copyBtn = $("btn-copy");
  copyBtn.onclick = () => {
    const box = document.createElement("textarea"); // clipboard.writeText exige https; isto funciona em http
    box.value = copyBtn.dataset.url;
    box.style.cssText = "position:fixed;opacity:0";
    document.body.appendChild(box);
    box.select();
    let ok = false;
    try { ok = document.execCommand("copy"); } catch (e) { /* tenta o texto de erro abaixo */ }
    box.remove();
    copyBtn.textContent = ok ? "link copiado" : "não consegui copiar";
    setTimeout(() => { copyBtn.textContent = "copiar link"; }, 2000);
  };
  // O aparelho não decodifica o vídeo (comum em celulares antigos): sugere o app.
  // Se o erro ou travamento acontecer no meio de um vídeo longo, tenta retomar do ponto atual antes de desistir.
  let stallTimer = null, recoverAttempts = 0, lastRecoverWindow = 0;
  function tryRecover() {
    clearTimeout(stallTimer);
    if (video.paused || video.ended || !video.currentTime) return false;
    const now = Date.now();
    if (now - lastRecoverWindow > 30000) { recoverAttempts = 0; lastRecoverWindow = now; }
    if (recoverAttempts >= 3) return false;
    recoverAttempts += 1;
    const pos = video.currentTime;
    const rate = video.playbackRate || 1;
    showNotice("Reconectando vídeo…");
    video.src = `/media/${id}`;
    video.load();
    video.addEventListener("loadedmetadata", () => {
      notice.hidden = true;
      if (pos > 0 && (!video.duration || pos < video.duration - 1)) video.currentTime = pos;
      video.playbackRate = rate;
      const p = video.play();
      if (p && p.catch) p.catch(() => {});
    }, { once: true });
    return true;
  }
  const scheduleStallRecovery = () => {
    clearTimeout(stallTimer);
    if (video.paused || video.ended) return;
    stallTimer = setTimeout(() => { tryRecover(); }, 4500);
  };
  video.addEventListener("stalled", scheduleStallRecovery);
  video.addEventListener("waiting", scheduleStallRecovery);
  video.addEventListener("playing", () => { clearTimeout(stallTimer); notice.hidden = true; });
  video.addEventListener("error", () => {
    if (tryRecover()) return;
    showNotice("Este aparelho não conseguiu tocar o vídeo aqui. Use “Reproduzir no app”.");
    if (appBox) appBox.hidden = false;
  });

  // --- legendas -------------------------------------------------------------
  // Lembra a escolha (idioma ou "sem legenda") entre vídeos, neste navegador.
  const subsSelect = $("subs");
  if (subsSelect) {
    const KEY = "tubee.sub";
    const tracks = Array.from(video.textTracks);
    const options = Array.from(subsSelect.options).slice(1); // pula "Sem legenda"
    let stored = null;
    try { stored = localStorage.getItem(KEY); } catch (e) { /* sem storage: segue sem lembrar */ }

    const initial = () => {
      if (stored === "off") return -1;
      if (stored !== null) {
        const exact = options.findIndex((o) => o.dataset.lang === stored);
        if (exact >= 0) return exact;
        const base = stored.split("-")[0];
        const near = options.findIndex((o) => o.dataset.lang.split("-")[0] === base);
        if (near >= 0) return near;
      }
      return 0; // sem preferência: mostra a primeira
    };
    const apply = (i) => {
      tracks.forEach((t, n) => { t.mode = n === i ? "showing" : "disabled"; });
      subsSelect.value = i < 0 ? "off" : String(i);
    };
    subsSelect.onchange = () => {
      const i = subsSelect.value === "off" ? -1 : parseInt(subsSelect.value, 10);
      apply(i);
      try { localStorage.setItem(KEY, i < 0 ? "off" : options[i].dataset.lang); } catch (e) { /* ok */ }
      subsSelect.blur();
    };
    apply(initial());
  }

  // --- estado visual --------------------------------------------------------
  const syncPlay = () => {
    $("btn-play").textContent = video.paused ? "▶" : "⏸";
    $("bigplay").hidden = !video.paused;
  };
  video.onplay = video.onpause = syncPlay;
  video.onvolumechange = () => { $("btn-mute").textContent = video.muted || video.volume === 0 ? "mudo" : "som"; };
  video.ontimeupdate = () => {
    $("time").textContent = `${fmt(video.currentTime)} / ${fmt(video.duration)}`;
    if (!seeking && video.duration) { seek.value = (video.currentTime / video.duration) * 1000; paint(seek); }
    if (!video.paused && Date.now() - lastSave > 5000) save();
  };

  // mostra a duração assim que o vídeo carrega (antes do primeiro play)
  video.addEventListener("loadedmetadata", () => {
    $("time").textContent = `${fmt(video.currentTime)} / ${fmt(video.duration)}`;
  });

  // --- progresso salvo ------------------------------------------------------
  function save(position = video.currentTime) {
    if (!video.duration) return;
    lastSave = Date.now();
    fetch(`/api/progress/${id}`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ position, duration: video.duration }),
      keepalive: true,
    });
  }
  video.addEventListener("pause", () => save());
  window.addEventListener("beforeunload", () => save());
  video.onended = () => {
    save(video.duration);
    if (nextId) location.href = `/watch/${nextId}?play=1`;
  };

  paint(seek); paint(volume);

  // --- atalhos de teclado ---------------------------------------------------
  document.addEventListener("keydown", (e) => {
    if (e.target.matches("input, select") || e.ctrlKey || e.altKey || e.metaKey) return;
    const key = e.key.toLowerCase();
    if (key === " " || key === "k") { e.preventDefault(); toggle(); }
    else if (key === "arrowleft" || key === "j") skip(-10);
    else if (key === "arrowright" || key === "l") skip(10);
    else if (key === "f") toggleFull();
    else if (key === "m") video.muted = !video.muted;
    else if (key === "c" && subsSelect) {
      subsSelect.value = subsSelect.value === "off" ? "0" : "off";
      subsSelect.onchange();
    }
  });
})();
