/**
 * O TEMPO · Guardião do Tempo (Rastreador de Atividades & Distrações)
 * Monitora tempo gasto em tarefas ou redes sociais com limites e alarmes.
 */

class GuardianTracker {
  constructor() {
    this.activeSession = null;
    this.timerInterval = null;
    this.alarmTriggered = false;

    this.initElements();
    this.bindEvents();
    this.restoreActiveSession();
  }

  initElements() {
    this.formRow = document.getElementById('guardian-form-row');
    this.inputTitle = document.getElementById('guardian-input-title');
    this.selectCategory = document.getElementById('guardian-select-category');
    this.selectLimit = document.getElementById('guardian-select-limit');
    this.btnStart = document.getElementById('btn-guardian-start');

    this.activeCard = document.getElementById('guardian-active-card');
    this.activeName = document.getElementById('guardian-active-name');
    this.activeMeta = document.getElementById('guardian-active-meta');
    this.activeTime = document.getElementById('guardian-active-time');
    this.btnStop = document.getElementById('btn-guardian-stop');
    this.btnCancel = document.getElementById('btn-guardian-cancel');
  }

  bindEvents() {
    this.btnStart.addEventListener('click', () => this.startSession());
    
    // Iniciar com Enter no campo de texto
    this.inputTitle.addEventListener('keydown', (e) => {
      if (e.key === 'Enter') {
        e.preventDefault();
        this.startSession();
      }
    });

    // Auto-identificação amigável de categoria pelo nome digitado
    this.inputTitle.addEventListener('input', (e) => {
      const val = e.target.value.toLowerCase();
      const distractionWords = ['youtube', 'insta', 'tiktok', 'twitter', 'x', 'jogo', 'game', 'reddit', 'netflix', 'anime', 'feed'];
      const focusWords = ['estudo', 'livro', 'leitura', 'código', 'programar', 'trabalho', 'reunião', 'escrever'];

      if (distractionWords.some(w => val.includes(w))) {
        this.selectCategory.value = 'distraction';
      } else if (focusWords.some(w => val.includes(w))) {
        this.selectCategory.value = 'focus';
      }
    });

    this.btnStop.addEventListener('click', () => this.stopSession(true));
    this.btnCancel.addEventListener('click', () => this.cancelSession());
  }

  // Restaura sessão em andamento caso a página tenha sido atualizada
  restoreActiveSession() {
    const saved = window.appStorage.getActiveGuardian();
    if (saved && saved.startTime) {
      this.activeSession = saved;
      this.alarmTriggered = saved.alarmTriggered || false;
      this.showActiveUI();
      this.runTimer();
    }
  }

  startSession() {
    const title = this.inputTitle.value.trim() || 'Atividade Livre';
    const category = this.selectCategory.value; // 'distraction' | 'focus'
    const limitMinutes = parseInt(this.selectLimit.value, 10);
    const limitSec = limitMinutes > 0 ? limitMinutes * 60 : 0;

    this.activeSession = {
      title,
      category,
      limitSec,
      startTime: Date.now(),
      alarmTriggered: false
    };

    this.alarmTriggered = false;
    window.appStorage.setActiveGuardian(this.activeSession);

    this.showActiveUI();
    this.runTimer();

    // Limpa campo para a próxima
    this.inputTitle.value = '';
  }

  showActiveUI() {
    this.formRow.style.display = 'none';
    this.activeCard.style.display = 'flex';

    const categoryLabel = this.activeSession.category === 'distraction' 
      ? '<span class="status-badge distraction">distração</span>' 
      : '<span class="status-badge focus">foco</span>';

    const icon = this.resolveIcon(this.activeSession.title);

    this.activeName.innerHTML = `${icon} ${this.activeSession.title} ${categoryLabel}`;
    
    if (this.activeSession.limitSec > 0) {
      const limitMin = Math.round(this.activeSession.limitSec / 60);
      this.activeMeta.textContent = `limite estipulado: ${limitMin} minutos`;
    } else {
      this.activeMeta.textContent = `modo livre sem limite (cronometrando)`;
    }
  }

  resolveIcon(title) {
    const lower = title.toLowerCase();
    if (lower.includes('youtube')) return '📺';
    if (lower.includes('insta') || lower.includes('tiktok') || lower.includes('feed')) return '📱';
    if (lower.includes('jogo') || lower.includes('game')) return '🎮';
    if (lower.includes('estudo') || lower.includes('livro') || lower.includes('leitura')) return '📚';
    if (lower.includes('código') || lower.includes('dev')) return '💻';
    return '⏱️';
  }

  runTimer() {
    if (this.timerInterval) clearInterval(this.timerInterval);

    const tick = () => {
      if (!this.activeSession) return;
      const elapsedSec = Math.floor((Date.now() - this.activeSession.startTime) / 1000);
      const limit = this.activeSession.limitSec;

      if (limit > 0) {
        // Modo com limite
        const remaining = limit - elapsedSec;
        if (remaining > 0) {
          this.activeTime.classList.remove('overtime');
          this.activeTime.textContent = this.formatTime(remaining);
          document.title = `(${this.formatTime(remaining)}) ${this.activeSession.title} · O Tempo`;
        } else {
          // Ultrapassou o limite!
          const overtimeSec = Math.abs(remaining);
          this.activeTime.classList.add('overtime');
          this.activeTime.textContent = `+${this.formatTime(overtimeSec)}`;
          document.title = `⚠️ (+${this.formatTime(overtimeSec)}) ${this.activeSession.title} · O Tempo`;

          if (!this.alarmTriggered) {
            this.triggerLimitAlarm(overtimeSec);
          }
        }
      } else {
        // Modo livre (conta progressivo)
        this.activeTime.classList.remove('overtime');
        this.activeTime.textContent = this.formatTime(elapsedSec);
        document.title = `(${this.formatTime(elapsedSec)}) ${this.activeSession.title} · O Tempo`;
      }
    };

    tick();
    this.timerInterval = setInterval(tick, 1000);
  }

  triggerLimitAlarm(overtimeSec) {
    this.alarmTriggered = true;
    this.activeSession.alarmTriggered = true;
    window.appStorage.setActiveGuardian(this.activeSession);

    // Toca som suave insistente
    window.appAudio.startContinuousAlarm();

    const limitMin = Math.round(this.activeSession.limitSec / 60);
    if (window.showAlarmModal) {
      window.showAlarmModal({
        title: `Tempo Esgotado: ${this.activeSession.title} ⏳`,
        description: `Você estipulou ${limitMin} minutos e o tempo acabou! É hora de retomar o controle da sua atenção.`,
        snoozeLabel: '+5 minutos',
        onSnooze: () => {
          // Acrescenta 5 minutos ao limite
          this.activeSession.limitSec += 5 * 60;
          this.alarmTriggered = false;
          this.activeSession.alarmTriggered = false;
          window.appStorage.setActiveGuardian(this.activeSession);
        },
        onConfirm: () => {
          this.stopSession(true);
        }
      });
    }
  }

  stopSession(saveToHistory = true) {
    if (!this.activeSession) return;

    if (this.timerInterval) {
      clearInterval(this.timerInterval);
      this.timerInterval = null;
    }

    const elapsedSec = Math.max(1, Math.floor((Date.now() - this.activeSession.startTime) / 1000));
    const startStr = new Date(this.activeSession.startTime).toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' });
    const endStr = new Date().toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' });

    if (saveToHistory) {
      let note = `${startStr} → ${endStr}`;
      if (this.activeSession.limitSec > 0) {
        const diff = elapsedSec - this.activeSession.limitSec;
        if (diff > 30) {
          const overMin = Math.round(diff / 60);
          note += ` · ultrapassou limite em ${overMin}m`;
        } else {
          note += ` · dentro do limite estipulado`;
        }
      }

      window.appStorage.addHistoryEntry({
        title: this.activeSession.title,
        category: this.activeSession.category,
        icon: this.resolveIcon(this.activeSession.title),
        durationSec: elapsedSec,
        limitSec: this.activeSession.limitSec,
        note: note,
        completedAt: endStr,
        dateStr: new Date().toISOString().slice(0, 10)
      });

      if (window.appHistory) {
        window.appHistory.render();
      }
    }

    this.activeSession = null;
    this.alarmTriggered = false;
    window.appStorage.setActiveGuardian(null);

    this.activeCard.style.display = 'none';
    this.formRow.style.display = 'flex';
    document.title = 'O Tempo · rede-off';
  }

  cancelSession() {
    if (confirm('Deseja descartar este monitoramento sem salvar no histórico?')) {
      this.stopSession(false);
    }
  }

  formatTime(seconds) {
    const mins = Math.floor(seconds / 60);
    const secs = seconds % 60;
    return `${String(mins).padStart(2, '0')}:${String(secs).padStart(2, '0')}`;
  }
}

window.GuardianTracker = GuardianTracker;
