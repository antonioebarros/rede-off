/**
 * O TEMPO · Sistema de Áudio (Web Audio API & Áudio Personalizado)
 * Sons suaves, relaxantes e com harmônicos bem desenhados para despertar sem estresse.
 */

class AudioManager {
  constructor() {
    this.ctx = null;
    this.activeAlarmInterval = null;
    this.customAudioElement = null;
  }

  // Inicializa ou retoma o AudioContext após interação do usuário
  getAudioContext() {
    if (!this.ctx) {
      const AudioCtx = window.AudioContext || window.webkitAudioContext;
      this.ctx = new AudioCtx();
    }
    if (this.ctx.state === 'suspended') {
      this.ctx.resume();
    }
    return this.ctx;
  }

  // Executa uma nota com decaimento exponencial suave (harmônica)
  playTone(freq, type = 'sine', startTime = 0, duration = 2.0, maxVol = 0.3) {
    const ctx = this.getAudioContext();
    const osc = ctx.createOscillator();
    const gain = ctx.createGain();

    osc.type = type;
    osc.frequency.setValueAtTime(freq, ctx.currentTime + startTime);

    // Envelope ASDR suave (sem clipping nem estalo)
    gain.gain.setValueAtTime(0.0001, ctx.currentTime + startTime);
    gain.gain.exponentialRampToValueAtTime(maxVol, ctx.currentTime + startTime + 0.02);
    gain.gain.exponentialRampToValueAtTime(0.0001, ctx.currentTime + startTime + duration);

    osc.connect(gain);
    gain.connect(ctx.destination);

    osc.start(ctx.currentTime + startTime);
    osc.stop(ctx.currentTime + startTime + duration);
  }

  // 1. Sino Tibetano / Zen Bowl
  playZenBowl(volume = 0.8) {
    const ctx = this.getAudioContext();
    const masterGain = ctx.createGain();
    masterGain.gain.setValueAtTime(volume * 0.7, ctx.currentTime);
    masterGain.connect(ctx.destination);

    // Frequência fundamental de cura/calma (432 Hz) e seus sobretons naturais
    const freqs = [
      { f: 432, gain: 0.45, dur: 3.5 },
      { f: 648, gain: 0.25, dur: 3.0 },
      { f: 864, gain: 0.15, dur: 2.2 },
      { f: 1192, gain: 0.08, dur: 1.5 }
    ];

    freqs.forEach(item => {
      const osc = ctx.createOscillator();
      const g = ctx.createGain();
      osc.type = 'sine';
      osc.frequency.setValueAtTime(item.f, ctx.currentTime);

      g.gain.setValueAtTime(0.0001, ctx.currentTime);
      g.gain.exponentialRampToValueAtTime(item.gain, ctx.currentTime + 0.025);
      g.gain.exponentialRampToValueAtTime(0.0001, ctx.currentTime + item.dur);

      osc.connect(g);
      g.connect(masterGain);

      osc.start(ctx.currentTime);
      osc.stop(ctx.currentTime + item.dur);
    });
  }

  // 2. Marimba Suave (Acorde Triádico Suave: Dó - Mi - Sol)
  playMarimba(volume = 0.8) {
    const ctx = this.getAudioContext();
    const notes = [
      { f: 523.25, delay: 0.0 },   // C5
      { f: 659.25, delay: 0.16 },  // E5
      { f: 783.99, delay: 0.32 },  // G5
      { f: 1046.50, delay: 0.48 }  // C6
    ];

    notes.forEach(note => {
      const t = ctx.currentTime + note.delay;
      const osc = ctx.createOscillator();
      const gain = ctx.createGain();

      // Mistura harmônica com toque amadeirado
      osc.type = 'triangle';
      osc.frequency.setValueAtTime(note.f, t);

      gain.gain.setValueAtTime(0.0001, t);
      gain.gain.exponentialRampToValueAtTime(volume * 0.45, t + 0.015);
      gain.gain.exponentialRampToValueAtTime(0.0001, t + 1.1);

      osc.connect(gain);
      gain.connect(ctx.destination);

      osc.start(t);
      osc.stop(t + 1.15);
    });
  }

  // 3. Chime Cristalino (Brisa celestial)
  playChime(volume = 0.8) {
    const ctx = this.getAudioContext();
    const notes = [
      { f: 880, delay: 0.0, dur: 1.8 },
      { f: 1320, delay: 0.12, dur: 2.0 },
      { f: 1760, delay: 0.24, dur: 2.2 }
    ];

    notes.forEach(n => {
      const t = ctx.currentTime + n.delay;
      const osc = ctx.createOscillator();
      const gain = ctx.createGain();

      osc.type = 'sine';
      osc.frequency.setValueAtTime(n.f, t);

      gain.gain.setValueAtTime(0.0001, t);
      gain.gain.exponentialRampToValueAtTime(volume * 0.3, t + 0.02);
      gain.gain.exponentialRampToValueAtTime(0.0001, t + n.dur);

      osc.connect(gain);
      gain.connect(ctx.destination);

      osc.start(t);
      osc.stop(t + n.dur);
    });
  }

  // 4. Pulso Calmo (batimento compassado)
  playPulse(volume = 0.8) {
    const ctx = this.getAudioContext();
    [0, 0.3, 0.6].forEach(delay => {
      const t = ctx.currentTime + delay;
      const osc = ctx.createOscillator();
      const gain = ctx.createGain();
      osc.type = 'sine';
      osc.frequency.setValueAtTime(440, t);

      gain.gain.setValueAtTime(0.0001, t);
      gain.gain.exponentialRampToValueAtTime(volume * 0.35, t + 0.02);
      gain.gain.exponentialRampToValueAtTime(0.0001, t + 0.22);

      osc.connect(gain);
      gain.connect(ctx.destination);

      osc.start(t);
      osc.stop(t + 0.25);
    });
  }

  // 5. Toca áudio personalizado do usuário
  async playCustomAudio(volume = 0.8) {
    try {
      const record = await window.appStorage.getCustomAudio();
      if (!record || !record.data) {
        // Fallback caso não tenha arquivo
        this.playZenBowl(volume);
        return;
      }

      if (this.customAudioElement) {
        this.customAudioElement.pause();
        this.customAudioElement.currentTime = 0;
      }

      this.customAudioElement = new Audio(record.data);
      this.customAudioElement.volume = Math.max(0, Math.min(1, volume));
      await this.customAudioElement.play();
    } catch (e) {
      console.warn('Falha ao tocar áudio customizado, usando fallback:', e);
      this.playZenBowl(volume);
    }
  }

  // Dispara o som configurado
  async triggerAlertSound() {
    const config = window.appStorage.getConfig();
    const volume = config.soundVolume ?? 0.8;

    switch (config.soundType) {
      case 'marimba':
        this.playMarimba(volume);
        break;
      case 'chime':
        this.playChime(volume);
        break;
      case 'pulse':
        this.playPulse(volume);
        break;
      case 'custom':
        await this.playCustomAudio(volume);
        break;
      case 'zen':
      default:
        this.playZenBowl(volume);
        break;
    }
  }

  // Inicia alarme contínuo (reitera suavemente a cada 4 segundos até o usuário confirmar)
  startContinuousAlarm() {
    this.stopAlarm();
    this.triggerAlertSound();

    this.activeAlarmInterval = setInterval(() => {
      this.triggerAlertSound();
    }, 4500);
  }

  // Para o alarme ativo
  stopAlarm() {
    if (this.activeAlarmInterval) {
      clearInterval(this.activeAlarmInterval);
      this.activeAlarmInterval = null;
    }
    if (this.customAudioElement) {
      this.customAudioElement.pause();
      this.customAudioElement.currentTime = 0;
      this.customAudioElement = null;
    }
  }
}

window.appAudio = new AudioManager();
