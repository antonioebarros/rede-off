/**
 * O TEMPO · Gerenciador de Armazenamento Local e IndexedDB
 * Persiste configurações, histórico e arquivos de áudio customizados.
 */

const DB_NAME = 'OTempoDB';
const DB_VERSION = 1;
const AUDIO_STORE = 'custom_audio';

class StorageManager {
  constructor() {
    this.db = null;
    this.initIndexedDB();
  }

  // Inicializa IndexedDB para áudios customizados
  initIndexedDB() {
    return new Promise((resolve, reject) => {
      const request = indexedDB.open(DB_NAME, DB_VERSION);

      request.onupgradeneeded = (e) => {
        const db = e.target.result;
        if (!db.objectStoreNames.contains(AUDIO_STORE)) {
          db.createObjectStore(AUDIO_STORE, { keyPath: 'id' });
        }
      };

      request.onsuccess = (e) => {
        this.db = e.target.result;
        resolve(this.db);
      };

      request.onerror = (e) => {
        console.error('Erro ao inicializar IndexedDB:', e.target.error);
        reject(e.target.error);
      };
    });
  }

  // Salva áudio customizado no IndexedDB
  async saveCustomAudio(file) {
    if (!this.db) await this.initIndexedDB();
    return new Promise((resolve, reject) => {
      const reader = new FileReader();
      reader.onload = () => {
        const transaction = this.db.transaction([AUDIO_STORE], 'readwrite');
        const store = transaction.objectStore(AUDIO_STORE);
        const record = {
          id: 'user_alarm_sound',
          name: file.name,
          type: file.type,
          data: reader.result, // DataURL
          updatedAt: Date.now()
        };
        const putRequest = store.put(record);
        putRequest.onsuccess = () => resolve(record);
        putRequest.onerror = (err) => reject(err);
      };
      reader.onerror = (err) => reject(err);
      reader.readAsDataURL(file);
    });
  }

  // Recupera áudio customizado
  async getCustomAudio() {
    if (!this.db) await this.initIndexedDB();
    return new Promise((resolve) => {
      try {
        const transaction = this.db.transaction([AUDIO_STORE], 'readonly');
        const store = transaction.objectStore(AUDIO_STORE);
        const getRequest = store.get('user_alarm_sound');
        getRequest.onsuccess = () => resolve(getRequest.result || null);
        getRequest.onerror = () => resolve(null);
      } catch (e) {
        resolve(null);
      }
    });
  }

  // Remove áudio customizado
  async deleteCustomAudio() {
    if (!this.db) await this.initIndexedDB();
    return new Promise((resolve) => {
      const transaction = this.db.transaction([AUDIO_STORE], 'readwrite');
      const store = transaction.objectStore(AUDIO_STORE);
      const req = store.delete('user_alarm_sound');
      req.onsuccess = () => resolve(true);
      req.onerror = () => resolve(false);
    });
  }

  // Configurações gerais (LocalStorage)
  getConfig() {
    const defaults = {
      pomodoroFocus: 25,
      pomodoroShortBreak: 5,
      pomodoroLongBreak: 15,
      pomodoroLongBreakInterval: 4,
      soundType: 'zen', // 'zen', 'marimba', 'chime', 'pulse', 'custom'
      soundVolume: 0.8,
      soundLoop: false,
      notificationsEnabled: true
    };
    try {
      const saved = localStorage.getItem('otempo_config');
      return saved ? { ...defaults, ...JSON.parse(saved) } : defaults;
    } catch (e) {
      return defaults;
    }
  }

  saveConfig(config) {
    try {
      localStorage.setItem('otempo_config', JSON.stringify(config));
    } catch (e) {
      console.error('Falha ao salvar config no localStorage', e);
    }
  }

  // Histórico de atividades
  getHistory() {
    try {
      const data = localStorage.getItem('otempo_history');
      return data ? JSON.parse(data) : [];
    } catch (e) {
      return [];
    }
  }

  saveHistory(history) {
    try {
      localStorage.setItem('otempo_history', JSON.stringify(history));
    } catch (e) {
      console.error('Falha ao salvar histórico no localStorage', e);
    }
  }

  addHistoryEntry(entry) {
    const history = this.getHistory();
    entry.id = Date.now().toString(36) + Math.random().toString(36).substr(2, 5);
    history.unshift(entry);
    this.saveHistory(history);
    return entry;
  }

  removeHistoryEntry(id) {
    let history = this.getHistory();
    history = history.filter(item => item.id !== id);
    this.saveHistory(history);
    return history;
  }

  clearHistory() {
    this.saveHistory([]);
  }

  // Pomodoro Ciclos do Dia
  getTodayCycles() {
    const today = new Date().toISOString().slice(0, 10);
    try {
      const data = localStorage.getItem('otempo_cycles');
      if (data) {
        const parsed = JSON.parse(data);
        if (parsed.date === today) return parsed.count;
      }
    } catch (e) {}
    return 0;
  }

  incrementTodayCycles() {
    const today = new Date().toISOString().slice(0, 10);
    const count = this.getTodayCycles() + 1;
    localStorage.setItem('otempo_cycles', JSON.stringify({ date: today, count }));
    return count;
  }

  // Estado do guardião ativo para sobreviver a recargas de página
  getActiveGuardian() {
    try {
      const data = localStorage.getItem('otempo_active_guardian');
      return data ? JSON.parse(data) : null;
    } catch (e) {
      return null;
    }
  }

  setActiveGuardian(state) {
    if (state === null) {
      localStorage.removeItem('otempo_active_guardian');
    } else {
      localStorage.setItem('otempo_active_guardian', JSON.stringify(state));
    }
  }
}

window.appStorage = new StorageManager();
