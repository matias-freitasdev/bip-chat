// Bip Chat — View: Notificações
// Lista notificações do usuário, marca como lida, exclui, exibe contador não lidas.
// Integra com notificationService (REST) e notificationWsService (WebSocket tempo real).

import { createElement, createIcon, createButton, createToast, createLoader, createEmptyState } from '../components/uiPrimitives.js';
import { notificationService } from '../services/notificationService.js';
import { notificationWsService } from '../services/notificationWsService.js';
import { soundManager } from '../core/soundManager.js';
import { escapeHtml } from '../components/uiPrimitives.js';

export class NotificationView {
  constructor({ onBack, currentUser }) {
    this.onBack = onBack;
    this.currentUser = currentUser;
    this.element = null;
    this.loading = false;
    this.error = null;
    this.unsubscribeService = null;
    this.unsubscribeWs = null;
  }

  render() {
    const container = createElement('div', {
      className: 'notification-view h-full flex flex-col bg-bip-void overflow-hidden',
    });

    // Header
    const header = createElement('div', {
      className: 'stage-header px-6 py-4 border-b border-bip-border flex-shrink-0 flex items-center justify-between',
    }, [
      createElement('div', { className: 'flex items-center gap-3 cursor-pointer', onclick: () => { if (this.onBack) this.onBack(); soundManager.play('button-click'); } }, [
        createElement('div', { className: 'w-8' }, [createIcon('<polyline points="15 18 9 12 15 6" />', 'w-4 h-4 text-bip-muted')]),
        createElement('div', { className: 'min-w-0' }, [
          createElement('div', { className: 'font-display text-base font-extrabold text-bip-sand truncate' }, [document.createTextNode('Notificações')]),
          createElement('div', { className: 'text-xs text-bip-muted truncate' }, [document.createTextNode('Atividades recentes e alertas')]),
        ]),
      ]),
      createElement('div', { className: 'flex items-center gap-2' }, [
        this.unreadBadgeEl = createElement('span', {
          className: `unread-badge px-2 py-0.5 rounded text-[10px] font-bold ${this.unreadCountElClass()}`,
        }, [document.createTextNode(String(notificationService.unreadCount))]),
        createButton({
          label: 'Marcar tudo como lida',
          variant: 'ghost',
          icon: null,
          disabled: notificationService.unreadCount === 0,
          onClick: () => { this.handleMarkAllRead(); soundManager.play('button-click'); },
        }),
      ]),
    ]);
    container.appendChild(header);

    // Content
    const content = createElement('div', { className: 'flex-1 overflow-y-auto p-4' });

    if (this.loading) {
      content.appendChild(createLoader());
    } else if (this.error) {
      content.appendChild(createElement('div', { className: 'empty-state' }, [
        createIcon('<circle cx="12" cy="8" r="7" /><path d="M8.215 13.207A3 3 0 1 0 4.469 17.44l7.435-3.717a3 3 0 1 0-3.689-0.517" />', 'w-12 h-12 text-bip-error'),
        createElement('h3', { className: 'text-bip-sand font-bold text-lg mb-2' }, [document.createTextNode('Erro ao carregar notificações')]),
        createElement('p', { className: 'text-bip-muted text-sm mb-4' }, [document.createTextNode(this.error)]),
        createButton({
          label: 'Tentar novamente',
          variant: 'primary',
          icon: null,
          onClick: () => { this.load(); soundManager.play('button-click'); },
        }),
      ]));
    } else if (notificationService.notifications.length === 0) {
      content.appendChild(createEmptyState({
        title: 'Sem notificações',
        message: 'Suas notificações aparecerão aqui.',
        iconSvg: '<path d="M13 16h-1v-4h-1m1-4h.01M21 12a9 9 0 11-18 0 9 9 0 0118 0z" />',
      }));
    } else {
      const list = createElement('div', { className: 'space-y-2' });
      notificationService.notifications.forEach((notif) => {
        list.appendChild(this.renderNotificationItem(notif));
      });
      content.appendChild(list);
    }

    container.appendChild(content);
    this.element = container;
    return container;
  }

  unreadCountElClass() {
    const count = notificationService.unreadCount;
    if (count === 0) return 'text-bip-muted bg-bip-surface border border-bip-border';
    return 'text-bip-sand bg-bip-moss border border-bip-moss/50';
  }

  renderNotificationItem(notif) {
    const isRead = notif.read === true;
    return createElement('div', {
      className: `notification-item p-3 rounded-md border ${isRead ? 'bg-bip-surface border-bip-border/50' : 'bg-bip-elevated border-bip-moss/30'} transition-colors`,
    }, [
      createElement('div', { className: 'flex justify-between items-start gap-3' }, [
        createElement('div', { className: 'flex-1 min-w-0' }, [
          createElement('div', { className: 'flex items-center gap-2 mb-1' }, [
            createElement('span', { className: `text-xs font-bold uppercase tracking-wider ${isRead ? 'text-bip-muted' : 'text-bip-moss'}` }, [document.createTextNode(escapeHtml(notif.type || 'notificação'))]),
            !isRead && createElement('span', { className: 'w-2 h-2 rounded-full bg-bip-moss' }),
          ]),
          createElement('div', { className: 'font-medium text-bip-sand truncate', title: escapeHtml(notif.title) }, [document.createTextNode(escapeHtml(notif.title))]),
          createElement('div', { className: 'text-sm text-bip-muted mt-1 line-clamp-2', title: escapeHtml(notif.content) }, [document.createTextNode(escapeHtml(notif.content))]),
          createElement('div', { className: 'text-[10px] text-bip-muted mt-2' }, [document.createTextNode(notif.created_at ? new Date(notif.created_at).toLocaleString() : '')]),
        ]),
        createElement('div', { className: 'flex items-center gap-1' }, [
          !isRead && createButton({
            label: 'Lida',
            variant: 'ghost',
            icon: null,
            onClick: (e) => { e.stopPropagation(); this.handleMarkRead(notif.id); soundManager.play('button-click'); },
          }),
          createButton({
            label: 'Excluir',
            variant: 'danger',
            icon: null,
            onClick: (e) => { e.stopPropagation(); this.handleDelete(notif.id); soundManager.play('button-click'); },
          }),
        ]),
      ]),
    ]);
  }

  async load() {
    this.loading = true;
    this.error = null;
    this.render();
    try {
      await notificationService.list();
      await notificationService.getUnreadCount();
    } catch (err) {
      this.error = err.message || 'Erro ao carregar notificações';
      createToast({ message: this.error, type: 'error' });
    } finally {
      this.loading = false;
      this.render();
    }
  }

  async handleMarkRead(notificationId) {
    try {
      await notificationService.markAsRead(notificationId);
      await notificationService.getUnreadCount();
      createToast({ message: 'Notificação marcada como lida', type: 'success' });
    } catch (err) {
      createToast({ message: err.message || 'Erro ao marcar como lida', type: 'error' });
    }
  }

  async handleMarkAllRead() {
    try {
      await notificationService.markAllAsRead();
      await notificationService.getUnreadCount();
      createToast({ message: 'Todas as notificações marcadas como lidas', type: 'success' });
    } catch (err) {
      createToast({ message: err.message || 'Erro ao marcar todas como lidas', type: 'error' });
    }
  }

  async handleDelete(notificationId) {
    if (!confirm('Excluir esta notificação?')) return;
    try {
      await notificationService.deleteNotification(notificationId);
      await notificationService.getUnreadCount();
      createToast({ message: 'Notificação excluída', type: 'success' });
    } catch (err) {
      createToast({ message: err.message || 'Erro ao excluir notificação', type: 'error' });
    }
  }

  _initServiceListeners() {
    this.unsubscribeService = notificationService.subscribe(() => {
      this.render();
    });
    this.unsubscribeWs = notificationWsService.subscribe((event) => {
      if (event.type === 'unread_count') {
        this.render();
      } else if (event.type === 'session_expired') {
        this.error = 'Sessão de notificações expirada. Faça login novamente.';
        this.render();
      } else if (event.type === 'status' && event.status === 'disconnected' && event.reason === 'session_expired') {
        this.error = 'Sessão de notificações expirada.';
        this.render();
      }
    });
  }

  destroy() {
    if (this.unsubscribeService) this.unsubscribeService();
    if (this.unsubscribeWs) this.unsubscribeWs();
  }

  mount(containerEl) {
    containerEl.innerHTML = '';
    containerEl.appendChild(this.render());
    this._initServiceListeners();
    this.load();
  }

  refresh() {
    this.render();
  }
}
