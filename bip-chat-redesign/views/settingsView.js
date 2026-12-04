// Bip Chat — View: Configurações
// Preferências locais (som, tema, notificações desktop) persistidas em localStorage.
// Nenhum endpoint de backend de configurações existe — tudo é local.

import { createElement, createIcon, createButton, createToast } from '../components/uiPrimitives.js';
import { soundManager } from '../core/soundManager.js';
import { authService } from '../core/authService.js';
import { store } from '../core/store.js';
import { escapeHtml } from '../components/uiPrimitives.js';

const STORAGE_KEY = 'bip_chat_settings';

export class SettingsView {
  constructor({ onBack, currentUser }) {
    this.onBack = onBack;
    this.currentUser = currentUser;
    this.element = null;
    this.settings = { ...store.state.settings };
    this.unsubscribe = null;
  }

  _loadSettings() {
    try {
      const raw = localStorage.getItem(STORAGE_KEY);
      if (raw) {
        this.settings = { ...this.settings, ...JSON.parse(raw) };
      }
    } catch (_) {}
    // Sincronizar som com o soundManager
    soundManager.setEnabled(Boolean(this.settings.soundEnabled));
    return this.settings;
  }

  _saveSettings() {
    try {
      localStorage.setItem(STORAGE_KEY, JSON.stringify(this.settings));
      store.setState({ settings: { ...this.settings } });
      soundManager.setEnabled(Boolean(this.settings.soundEnabled));
    } catch (_) {}
  }

  render() {
    const settings = this._loadSettings();
    const user = authService.user || this.currentUser || null;

    const container = createElement('div', {
      className: 'settings-view h-full flex flex-col bg-bip-void overflow-hidden',
    });

    // Header
    const header = createElement('div', {
      className: 'stage-header px-6 py-4 border-b border-bip-border flex-shrink-0 flex items-center justify-between',
    }, [
      createElement('div', { className: 'flex items-center gap-3 cursor-pointer', onclick: () => { if (this.onBack) this.onBack(); soundManager.play('button-click'); } }, [
        createElement('div', { className: 'w-8' }, [createIcon('<polyline points="15 18 9 12 15 6" />', 'w-4 h-4 text-bip-muted')]),
        createElement('div', { className: 'min-w-0' }, [
          createElement('div', { className: 'font-display text-base font-extrabold text-bip-sand truncate' }, [document.createTextNode('Configurações')]),
          createElement('div', { className: 'text-xs text-bip-muted truncate' }, [document.createTextNode('Preferências da sua conta')]),
        ]),
      ]),
      createElement('div', { className: 'flex items-center gap-2' }),
    ]);
    container.appendChild(header);

    // Content
    const content = createElement('div', { className: 'flex-1 overflow-y-auto p-6' });

    // Seção: Conta
    const accountSection = createElement('div', { className: 'mb-8' });
    accountSection.appendChild(createElement('div', { className: 'px-2 mb-4' }, [
      createElement('span', { className: 'text-[10px] font-bold uppercase tracking-wider text-bip-muted' }, [document.createTextNode('Conta')]),
    ]));
    accountSection.appendChild(this.renderSettingRow({
      label: 'Nome de usuário',
      value: user ? escapeHtml(user.username || `Usuário ${user.id}`) : '—',
      icon: '<path d="M19 21v-2a4 4 0 0 0-4-4H5a4 4 0 0 0-4 4v2" /><circle cx="9" cy="7" r="4" /><path d="M23 21v-2a4 4 0 0 0-3-3.87" /><path d="M16 3.13a4 4 0 0 1 0 7.75" />',
    }));
    accountSection.appendChild(this.renderSettingRow({
      label: 'E-mail',
      value: user ? escapeHtml(user.email || '—') : '—',
      icon: '<path d="M4 4h16c1.1 0 2 .9 2 2v12c0 1.1-.9 2-2 2H4c-1.1 0-2-.9-2-2V6c0-1.1.9-2 2-2z" /><polyline points="22,6 12,13 2,6" />',
    }));
    content.appendChild(accountSection);

    // Seção: Preferências
    const prefsSection = createElement('div', { className: 'mb-8' });
    prefsSection.appendChild(createElement('div', { className: 'px-2 mb-4' }, [
      createElement('span', { className: 'text-[10px] font-bold uppercase tracking-wider text-bip-muted' }, [document.createTextNode('Preferências')]),
    ]));

    prefsSection.appendChild(this.renderToggleRow({
      label: 'Sons da interface',
      description: 'Ativar ou desativar efeitos sonoros (mensagens, notificações, cliques).',
      checked: Boolean(settings.soundEnabled),
      onChange: (checked) => { this.settings.soundEnabled = checked; this._saveSettings(); soundManager.play('button-click'); },
      icon: '<path d="M11.53 8.71a1 1 0 0 1 1.38-.29l2.22 1.11a1 1 0 0 1 0 1.74l-2.22 1.11a1 1 0 0 1-1.38-.29L9.3 10.21a1 1 0 0 1 0-1.5zM3.34 3.87a1 1 0 0 1 .3-.12l2.22 1.11A1 1 0 0 1 6 6.22V12c0 .55.45 1 1 1h12c.55 0 1-.45 1-1V6.22a1 1 0 0 1 .14-.31l2.22-1.11a1 1 0 0 1 1.08-.29l1.44.72a1 1 0 0 1 .3 1.58L15.57 13.5a1 1 0 0 1-1.38-.29L11.53 11.29A1 1 0 0 1 10 12v-2c0-.55.45-1 1-1z" />',
    }));

    prefsSection.appendChild(this.renderToggleRow({
      label: 'Tema escuro',
      description: 'A aparência do Bip Chat Redesign usa tema escuro por padrão.',
      checked: settings.theme === 'dark',
      onChange: (checked) => { this.settings.theme = checked ? 'dark' : 'light'; this._saveSettings(); },
      icon: '<path d="M21 12.79A9 9 0 1 1 11.21 3 7 7 0 0 1 21 12.79z" />',
    }));

    prefsSection.appendChild(this.renderToggleRow({
      label: 'Notificações desktop',
      description: 'Exibir notificações do navegador quando novas mensagens chegarem.',
      checked: Boolean(settings.desktopNotifications),
      onChange: (checked) => { this.settings.desktopNotifications = checked; this._saveSettings(); },
      icon: '<path d="M18 16V6a1 1 0 0 0-1-1H13V1a1 1 0 0 0-1-1H3a1 1 0 0 0-1 1v10a1 1 0 0 0 1 1h6v10a1 1 0 0 0 1 1h10a1 1 0 0 0 1-1z" /><line x1="8" y1="2" x2="8" y2="14" /><line x1="16" y1="16" x2="16" y2="10" />',
    }));

    content.appendChild(prefsSection);

    // Seção: Ações
    const actionsSection = createElement('div', { className: 'space-y-2' });
    actionsSection.appendChild(createButton({
      label: 'Restaurar padrões',
      variant: 'ghost',
      icon: null,
      onClick: () => {
        this.settings = { soundEnabled: true, theme: 'dark', desktopNotifications: true };
        this._saveSettings();
        this.render();
        createToast({ message: 'Configurações restauradas aos padrões', type: 'info' });
      },
    }));
    content.appendChild(actionsSection);

    container.appendChild(content);
    this.element = container;
    return container;
  }

  renderSettingRow({ label, value, icon }) {
    return createElement('div', { className: 'setting-row flex items-center justify-between gap-3 px-3 py-2 rounded-md bg-bip-elevated mb-2' }, [
      createElement('div', { className: 'flex items-center gap-3' }, [
        createElement('div', { className: 'flex h-8 w-8 items-center justify-center rounded-full bg-bip-bark shrink-0' }, [createIcon(icon, 'w-4 h-4 text-bip-clay')]),
        createElement('div', { className: 'min-w-0' }, [
          createElement('div', { className: 'text-sm text-bip-sand truncate' }, [document.createTextNode(label)]),
        ]),
      ]),
      createElement('div', { className: 'text-sm text-bip-muted truncate text-right' }, [document.createTextNode(value)]),
    ]);
  }

  renderToggleRow({ label, description, checked, onChange, icon }) {
    return createElement('div', { className: 'setting-row flex items-center justify-between gap-3 px-3 py-2 rounded-md bg-bip-elevated mb-2' }, [
      createElement('div', { className: 'flex items-center gap-3' }, [
        createElement('div', { className: 'flex h-8 w-8 items-center justify-center rounded-full bg-bip-bark shrink-0' }, [createIcon(icon, 'w-4 h-4 text-bip-clay')]),
        createElement('div', { className: 'min-w-0' }, [
          createElement('div', { className: 'text-sm text-bip-sand truncate' }, [document.createTextNode(label)]),
          createElement('div', { className: 'text-[10px] text-bip-muted' }, [document.createTextNode(description)]),
        ]),
      ]),
      createElement('button', {
        className: `toggle-switch ${checked ? 'toggle-switch-active' : ''}`,
        role: 'switch',
        'aria-checked': String(checked),
        onclick: () => { onChange(!checked); this.render(); },
      }, [
        createElement('span', { className: 'toggle-knob' }),
      ]),
    ]);
  }

  destroy() {
    if (this.unsubscribe) this.unsubscribe();
  }

  mount(containerEl) {
    containerEl.innerHTML = '';
    containerEl.appendChild(this.render());
  }

  refresh() {
    this.render();
  }
}
