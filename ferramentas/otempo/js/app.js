/**
 * O TEMPO · Orquestrador Principal da Aplicação
 * Gerencia abas, atalhos, configurações de áudio e modal de alerta.
 */

document.addEventListener('DOMContentLoaded', () => {
  // Inicialização de Instâncias
  const pomodoro = new PomodoroTimer();
  const guardian = new GuardianTracker();
  const history = new HistoryManager();

  window.appPomodoro = pomodoro;
  window.appGuardian = guardian;
  window.appHistory = history;

  // Gerenciamento de Abas
  const tabButtons = document.querySelectorAll('.nav-tabs .tab-btn');
  const panels = {
    pomodoro: document.getElementById('panel-pomodoro'),
    guardian: document.getElementById('panel-guardian'),
    history: document.getElementById('panel-history'),
    settings: document.getElementById('panel-settings')
  };

  tabButtons.forEach(btn => {
    btn.addEventListener('click', () => {
      const tabKey = btn.dataset.tab;
      
      tabButtons.forEach(b => b.classList.remove('active'));
      btn.classList.add('active');

      Object.keys(panels).forEach(key => {
        if (panels[key]) {
          panels[key].style.display = (key === tabKey) ? 'flex' : 'none';
        }
      });

      if (tabKey === 'history') {
        history.render();
      }
    });
  });

  // Configurações de Áudio e Notificações
  initAudioSettings();
  initNotificationPermission();
  setupAlarmModal();
});

// Inicialização e vínculo das configurações de áudio
function initAudioSettings() {
  const selectSound = document.getElementById('select-sound-type');
  const sliderVolume = document.getElementById('slider-sound-volume');
  const labelVolume = document.getElementById('label-sound-volume');
  const btnTestSound = document.getElementById('btn-test-sound');
  const inputAudioFile = document.getElementById('input-audio-file');
  const customAudioStatus = document.getElementById('custom-audio-status');
  const btnRemoveCustomAudio = document.getElementById('btn-remove-custom-audio');

  const config = window.appStorage.getConfig();

  if (selectSound) selectSound.value = config.soundType || 'zen';
  if (sliderVolume) {
    sliderVolume.value = Math.round((config.soundVolume ?? 0.8) * 100);
    if (labelVolume) labelVolume.textContent = `${sliderVolume.value}%`;
  }

  // Verifica se há áudio customizado salvo
  window.appStorage.getCustomAudio().then(record => {
    if (record && customAudioStatus) {
      customAudioStatus.textContent = `áudio ativo: ${record.name}`;
      if (btnRemoveCustomAudio) btnRemoveCustomAudio.style.display = 'inline-flex';
    }
  });

  if (selectSound) {
    selectSound.addEventListener('change', (e) => {
      const newConfig = window.appStorage.getConfig();
      newConfig.soundType = e.target.value;
      window.appStorage.saveConfig(newConfig);
    });
  }

  if (sliderVolume) {
    sliderVolume.addEventListener('input', (e) => {
      const vol = parseInt(e.target.value, 10) / 100;
      if (labelVolume) labelVolume.textContent = `${e.target.value}%`;
      const newConfig = window.appStorage.getConfig();
      newConfig.soundVolume = vol;
      window.appStorage.saveConfig(newConfig);
    });
  }

  if (btnTestSound) {
    btnTestSound.addEventListener('click', () => {
      window.appAudio.triggerAlertSound();
    });
  }

  // Upload de arquivo de áudio próprio
  if (inputAudioFile) {
    inputAudioFile.addEventListener('change', async (e) => {
      const file = e.target.files[0];
      if (!file) return;

      if (!file.type.startsWith('audio/')) {
        alert('Por favor, selecione um arquivo de áudio válido (.mp3, .wav, .ogg).');
        return;
      }

      try {
        await window.appStorage.saveCustomAudio(file);
        if (customAudioStatus) {
          customAudioStatus.textContent = `áudio ativo: ${file.name}`;
        }
        if (btnRemoveCustomAudio) btnRemoveCustomAudio.style.display = 'inline-flex';
        
        // Ativa o tipo customizado automaticamente
        if (selectSound) {
          selectSound.value = 'custom';
          const newConfig = window.appStorage.getConfig();
          newConfig.soundType = 'custom';
          window.appStorage.saveConfig(newConfig);
        }

        // Toca prévia do áudio carregado
        window.appAudio.playCustomAudio();
      } catch (err) {
        console.error('Falha ao salvar áudio customizado:', err);
        alert('Não foi possível salvar este áudio no armazenamento do navegador.');
      }
    });
  }

  if (btnRemoveCustomAudio) {
    btnRemoveCustomAudio.addEventListener('click', async () => {
      await window.appStorage.deleteCustomAudio();
      if (customAudioStatus) customAudioStatus.textContent = 'nenhum arquivo personalizado carregado';
      btnRemoveCustomAudio.style.display = 'none';
      if (selectSound && selectSound.value === 'custom') {
        selectSound.value = 'zen';
        const newConfig = window.appStorage.getConfig();
        newConfig.soundType = 'zen';
        window.appStorage.saveConfig(newConfig);
      }
    });
  }
}

// Permissão de Notificações do Navegador
function initNotificationPermission() {
  if ('Notification' in window && Notification.permission === 'default') {
    document.addEventListener('click', () => {
      if (Notification.permission === 'default') {
        Notification.requestPermission();
      }
    }, { once: true });
  }
}

function sendDesktopNotification(title, body) {
  if ('Notification' in window && Notification.permission === 'granted') {
    try {
      new Notification(title, {
        body: body,
        icon: 'assets/icon.svg'
      });
    } catch (e) {
      console.warn('Erro ao disparar notificação:', e);
    }
  }
}

// Modal de Alarme / Tempo Esgotado
function setupAlarmModal() {
  const overlay = document.getElementById('alarm-overlay');
  const titleEl = document.getElementById('alarm-modal-title');
  const descEl = document.getElementById('alarm-modal-desc');
  const btnDismiss = document.getElementById('btn-alarm-dismiss');
  const btnSnooze = document.getElementById('btn-alarm-snooze');

  let currentOnConfirm = null;
  let currentOnSnooze = null;

  window.showAlarmModal = ({ title, description, snoozeLabel, onSnooze, onConfirm }) => {
    titleEl.textContent = title;
    descEl.textContent = description;

    currentOnConfirm = onConfirm;
    currentOnSnooze = onSnooze;

    if (snoozeLabel && onSnooze) {
      btnSnooze.textContent = snoozeLabel;
      btnSnooze.style.display = 'inline-flex';
    } else {
      btnSnooze.style.display = 'none';
    }

    overlay.style.display = 'flex';
    sendDesktopNotification(title, description);
  };

  const closeAlarm = () => {
    window.appAudio.stopAlarm();
    overlay.style.display = 'none';
  };

  btnDismiss.addEventListener('click', () => {
    closeAlarm();
    if (typeof currentOnConfirm === 'function') {
      currentOnConfirm();
    }
  });

  btnSnooze.addEventListener('click', () => {
    closeAlarm();
    if (typeof currentOnSnooze === 'function') {
      currentOnSnooze();
    }
  });

  // Fechar com a tecla ESC
  window.addEventListener('keydown', (e) => {
    if (e.key === 'Escape' && overlay.style.display === 'flex') {
      closeAlarm();
      if (typeof currentOnConfirm === 'function') {
        currentOnConfirm();
      }
    }
  });
}
