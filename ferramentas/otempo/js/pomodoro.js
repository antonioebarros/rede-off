/**
 * O TEMPO · Módulo do Relógio Pomodoro
 * Controle de ciclos de foco, pausas curtas e longas com barra de progresso e notificações.
 */

class PomodoroTimer {
  constructor() {
    this.currentMode = 'focus'; // 'focus' | 'shortBreak' | 'longBreak'
    this.status = 'idle'; // 'idle' | 'running' | 'paused'
    this.totalSeconds = 25 * 60;
    this.remainingSeconds = 25 * 60;
    this.timerInterval = null;
    this.completedInCycle = 0; // 0 a 4
    
    this.initElements();
    this.bindEvents();
    this.loadSettings();
    this.updateDisplay();
  }

  initElements() {
    this.digitsEl = document.getElementById('pomodoro-digits');
    this.labelEl = document.getElementById('pomodoro-label');
    this.progressFillEl = document.getElementById('pomodoro-progress-fill');
    this.startBtn = document.getElementById('btn-pomodoro-start');
    this.resetBtn = document.getElementById('btn-pomodoro-reset');
    this.skipBtn = document.getElementById('btn-pomodoro-skip');
    this.cycleDots = document.querySelectorAll('.cycle-dot');
    this.modePills = document.querySelectorAll('.mode-pill');
  }

  loadSettings() {
    const config = window.appStorage.getConfig();
    this.focusDuration = (config.pomodoroFocus || 25) * 60;
    this.shortBreakDuration = (config.pomodoroShortBreak || 5) * 60;
    this.longBreakDuration = (config.pomodoroLongBreak || 15) * 60;
    this.setMode(this.currentMode, false);
  }

  bindEvents() {
    this.startBtn.addEventListener('click', () => this.toggleStart());
    this.resetBtn.addEventListener('click', () => this.reset());
    this.skipBtn.addEventListener('click', () => this.skip());

    this.modePills.forEach(pill => {
      pill.addEventListener('click', (e) => {
        const mode = e.currentTarget.dataset.mode;
        this.setMode(mode, true);
      });
    });
  }

  setMode(mode, resetTimer = true) {
    this.currentMode = mode;

    this.modePills.forEach(p => {
      p.classList.toggle('active', p.dataset.mode === mode);
    });

    if (mode === 'focus') {
      this.totalSeconds = this.focusDuration;
      this.labelEl.textContent = 'foco profundo';
    } else if (mode === 'shortBreak') {
      this.totalSeconds = this.shortBreakDuration;
      this.labelEl.textContent = 'pausa curta';
    } else if (mode === 'longBreak') {
      this.totalSeconds = this.longBreakDuration;
      this.labelEl.textContent = 'pausa longa';
    }

    if (resetTimer) {
      this.pause();
      this.remainingSeconds = this.totalSeconds;
    }

    this.updateDisplay();
  }

  toggleStart() {
    if (this.status === 'running') {
      this.pause();
    } else {
      this.start();
    }
  }

  start() {
    if (this.status === 'running') return;
    this.status = 'running';
    this.startBtn.textContent = 'pausar';
    this.startBtn.classList.add('active');

    const startTime = Date.now();
    const initialRemaining = this.remainingSeconds;

    this.timerInterval = setInterval(() => {
      const elapsed = Math.floor((Date.now() - startTime) / 1000);
      this.remainingSeconds = Math.max(0, initialRemaining - elapsed);

      this.updateDisplay();

      if (this.remainingSeconds <= 0) {
        this.onComplete();
      }
    }, 500);
  }

  pause() {
    this.status = 'paused';
    if (this.timerInterval) {
      clearInterval(this.timerInterval);
      this.timerInterval = null;
    }
    this.startBtn.textContent = 'iniciar';
    this.startBtn.classList.remove('active');
  }

  reset() {
    this.pause();
    this.remainingSeconds = this.totalSeconds;
    this.updateDisplay();
  }

  skip() {
    this.pause();
    this.advanceMode();
  }

  onComplete() {
    this.pause();
    
    // Dispara alarme suave
    window.appAudio.startContinuousAlarm();

    const isFocus = this.currentMode === 'focus';
    const message = isFocus 
      ? 'Excelente! Seu ciclo de foco terminou. Hora de descansar a mente.' 
      : 'Pausa finalizada! Pronto para retornar ao foco?';

    // Grava no histórico se foi foco
    if (isFocus) {
      this.completedInCycle = (this.completedInCycle + 1) % 4;
      window.appStorage.incrementTodayCycles();
      
      const minutesSpent = Math.round(this.totalSeconds / 60);
      window.appStorage.addHistoryEntry({
        title: 'Sessão Pomodoro',
        category: 'focus',
        icon: '🍅',
        durationSec: this.totalSeconds,
        limitSec: this.totalSeconds,
        note: `${minutesSpent}m de foco profundo concluído`,
        completedAt: new Date().toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' }),
        dateStr: new Date().toISOString().slice(0, 10)
      });

      if (window.appHistory) {
        window.appHistory.render();
      }
    }

    // Modal de Alarme
    if (window.showAlarmModal) {
      window.showAlarmModal({
        title: isFocus ? 'Foco Concluído 🎯' : 'Pausa Concluída ☕',
        description: message,
        onConfirm: () => {
          this.advanceMode();
        }
      });
    }

    this.updateCycleDots();
    this.updateDisplay();
  }

  advanceMode() {
    if (this.currentMode === 'focus') {
      if (this.completedInCycle === 0) {
        this.setMode('longBreak', true);
      } else {
        this.setMode('shortBreak', true);
      }
    } else {
      this.setMode('focus', true);
    }
  }

  updateCycleDots() {
    this.cycleDots.forEach((dot, index) => {
      dot.classList.toggle('filled', index < this.completedInCycle);
    });
  }

  updateDisplay() {
    const mins = Math.floor(this.remainingSeconds / 60);
    const secs = this.remainingSeconds % 60;
    const formatted = `${String(mins).padStart(2, '0')}:${String(secs).padStart(2, '0')}`;

    this.digitsEl.textContent = formatted;

    const progress = ((this.totalSeconds - this.remainingSeconds) / this.totalSeconds) * 100;
    this.progressFillEl.style.width = `${progress}%`;

    // Atualiza o título da aba do navegador para visibilidade instantânea
    if (this.status === 'running') {
      const modeName = this.currentMode === 'focus' ? 'Foco' : 'Pausa';
      document.title = `(${formatted}) ${modeName} · O Tempo`;
    }
  }
}

window.PomodoroTimer = PomodoroTimer;
