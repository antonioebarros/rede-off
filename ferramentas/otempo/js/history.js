/**
 * O TEMPO · Módulo de Histórico e Consciência Temporal
 * Exibe as atividades do dia, proporção de foco vs. distração e cartões estilizados.
 */

class HistoryManager {
  constructor() {
    this.listContainer = document.getElementById('history-list');
    this.quickListContainer = document.getElementById('guardian-quick-list');
    this.btnClearAll = document.getElementById('btn-clear-history');
    this.statTotalTime = document.getElementById('stat-total-time');
    this.statFocusTime = document.getElementById('stat-focus-time');
    this.statDistractionTime = document.getElementById('stat-distraction-time');
    this.ratioBarFocus = document.getElementById('ratio-fill-focus') || document.getElementById('ratio-bar-focus');
    this.ratioBarDistraction = document.getElementById('ratio-fill-distraction') || document.getElementById('ratio-bar-distraction');
    this.ratioLegendFocus = document.getElementById('ratio-legend-focus');
    this.ratioLegendDistraction = document.getElementById('ratio-legend-distraction');

    this.bindEvents();
    this.render();
  }

  bindEvents() {
    if (this.btnClearAll) {
      this.btnClearAll.addEventListener('click', () => {
        if (confirm('Deseja realmente limpar todo o histórico de atividades?')) {
          window.appStorage.clearHistory();
          this.render();
        }
      });
    }

    const handleRemoveClick = (e) => {
      const removeBtn = e.target.closest('.btn-remove-item');
      if (removeBtn) {
        const id = removeBtn.dataset.id;
        window.appStorage.removeHistoryEntry(id);
        this.render();
      }
    };

    if (this.listContainer) {
      this.listContainer.addEventListener('click', handleRemoveClick);
    }
    if (this.quickListContainer) {
      this.quickListContainer.addEventListener('click', handleRemoveClick);
    }
  }

  render() {
    const history = window.appStorage.getHistory();
    const todayStr = new Date().toISOString().slice(0, 10);

    // Filtra histórico de hoje para as métricas diárias
    const todayItems = history.filter(item => item.dateStr === todayStr);

    this.updateAnalytics(todayItems);
    this.renderList(history);
    this.renderQuickList(todayItems.slice(0, 3));
  }

  updateAnalytics(items) {
    let focusSec = 0;
    let distractionSec = 0;

    items.forEach(item => {
      const dur = item.durationSec || 0;
      if (item.category === 'focus') {
        focusSec += dur;
      } else {
        distractionSec += dur;
      }
    });

    const totalSec = focusSec + distractionSec;

    this.statTotalTime.textContent = this.formatDuration(totalSec);
    this.statFocusTime.textContent = this.formatDuration(focusSec);
    this.statDistractionTime.textContent = this.formatDuration(distractionSec);

    if (totalSec > 0) {
      const focusPercent = Math.round((focusSec / totalSec) * 100);
      const distractionPercent = 100 - focusPercent;

      this.ratioBarFocus.style.width = `${focusPercent}%`;
      this.ratioBarDistraction.style.width = `${distractionPercent}%`;

      this.ratioLegendFocus.textContent = `foco: ${focusPercent}%`;
      this.ratioLegendDistraction.textContent = `distração: ${distractionPercent}%`;
    } else {
      this.ratioBarFocus.style.width = '0%';
      this.ratioBarDistraction.style.width = '0%';
      this.ratioLegendFocus.textContent = 'foco: 0%';
      this.ratioLegendDistraction.textContent = 'distração: 0%';
    }
  }

  renderList(items) {
    if (!this.listContainer) return;

    if (items.length === 0) {
      this.listContainer.innerHTML = `
        <div class="empty-state">
          nenhuma atividade registrada ainda. inicie uma sessão no pomodoro ou no guardião!
        </div>
      `;
      return;
    }

    this.listContainer.innerHTML = items.map(item => {
      const isFocus = item.category === 'focus';
      const badgeClass = isFocus ? 'focus' : 'distraction';
      const badgeText = isFocus ? 'foco' : 'distração';
      const icon = item.icon || (isFocus ? '🎯' : '⏱️');
      const durationStr = this.formatDuration(item.durationSec || 0);

      return `
        <div class="history-item">
          <div class="history-item-left">
            <div class="history-icon-badge">${icon}</div>
            <div class="history-details">
              <div class="history-item-title">
                ${this.escapeHtml(item.title)}
                <span class="status-badge ${badgeClass}">${badgeText}</span>
              </div>
              <div class="history-item-sub">
                <span>${item.note || ''}</span>
              </div>
            </div>
          </div>
          <div style="display: flex; align-items: center; gap: 14px;">
            <div class="history-item-time">${durationStr}</div>
            <button class="btn-secondary btn-remove-item danger" data-id="${item.id}" title="Remover atividade">
              remover
            </button>
          </div>
        </div>
      `;
    }).join('');
  }

  renderQuickList(items) {
    if (!this.quickListContainer) return;

    if (items.length === 0) {
      this.quickListContainer.innerHTML = `
        <div class="empty-state" style="padding: 16px;">
          nenhuma atividade registrada hoje ainda.
        </div>
      `;
      return;
    }

    this.quickListContainer.innerHTML = items.map(item => {
      const isFocus = item.category === 'focus';
      const badgeClass = isFocus ? 'focus' : 'distraction';
      const badgeText = isFocus ? 'foco' : 'distração';
      const icon = item.icon || (isFocus ? '🎯' : '⏱️');
      const durationStr = this.formatDuration(item.durationSec || 0);

      return `
        <div class="history-item">
          <div class="history-item-left">
            <div class="history-icon-badge">${icon}</div>
            <div class="history-details">
              <div class="history-item-title">
                ${this.escapeHtml(item.title)}
                <span class="status-badge ${badgeClass}">${badgeText}</span>
              </div>
              <div class="history-item-sub">
                <span>${item.note || ''}</span>
              </div>
            </div>
          </div>
          <div style="display: flex; align-items: center; gap: 14px;">
            <div class="history-item-time">${durationStr}</div>
            <button class="btn-secondary btn-remove-item danger" data-id="${item.id}" title="Remover atividade">
              remover
            </button>
          </div>
        </div>
      `;
    }).join('');
  }

  formatDuration(seconds) {
    if (seconds <= 0) return '0m';
    const hrs = Math.floor(seconds / 3600);
    const mins = Math.floor((seconds % 3600) / 60);
    const secs = seconds % 60;

    if (hrs > 0) {
      return `${hrs}h ${mins}m`;
    }
    if (mins > 0) {
      return `${mins}m ${secs}s`;
    }
    return `${secs}s`;
  }

  escapeHtml(str) {
    if (!str) return '';
    return str.replace(/[&<>"']/g, (m) => ({
      '&': '&amp;',
      '<': '&lt;',
      '>': '&gt;',
      '"': '&quot;',
      "'": '&#39;'
    })[m]);
  }
}

window.HistoryManager = HistoryManager;
