// Bip Chat — Componentes: Painel Principal
// Área central onde o conteúdo selecionado é apresentado.
// Integra com ConversationView e GroupView para dados reais via REST/WebSocket.

import { createElement, createIcon, createEmptyState } from './uiPrimitives.js';
import { ConversationView } from '../views/conversationView.js';
import { GroupView } from '../views/groupView.js';
import { FriendshipView } from '../views/friendshipView.js';
import { GroupInvitationView } from '../views/groupInvitationView.js';
import { NotificationView } from '../views/notificationView.js';
import { SettingsView } from '../views/settingsView.js';

export class MainStage {
  constructor({ onSendMessage, onChannelSelect, currentUser }) {
    this.onSendMessage = onSendMessage;
    this.onChannelSelect = onChannelSelect;
    this.currentUser = currentUser;
    this.element = null;
    this.view = 'home';
    this.conversationView = null;
    this.groupView = null;
    this.friendshipView = null;
    this.groupInvitationView = null;
    this.notificationView = null;
    this.settingsView = null;
  }

  render() {
    const stage = createElement('main', {
      id: 'mainStage',
      className: 'main-stage',
    });

    const header = createElement('div', { className: 'stage-header' });

    if (this.view === 'dms' || this.view === 'groups') {
      header.appendChild(createElement('div', { className: 'flex items-center gap-3' }, [
        createElement('div', {
          className: 'flex h-11 w-11 items-center justify-center rounded-full border border-bip-border bg-bip-bark shrink-0',
          style: `color: ${this.currentUser?.accent || '#C29E73'};`,
        }, [document.createTextNode(this.getViewTitle().charAt(0).toUpperCase())]),
        createElement('div', { className: 'min-w-0' }, [
          createElement('div', { className: 'font-display text-base font-extrabold text-bip-sand truncate' }, [document.createTextNode(this.getViewTitle())]),
          createElement('div', { className: 'text-xs text-bip-muted truncate' }, [document.createTextNode(this.getViewSubtitle())]),
        ]),
      ]));
      header.appendChild(createElement('div', { className: 'flex items-center gap-2' }));
    } else {
      header.appendChild(createElement('div', { className: 'flex items-center gap-3' }, [
        createElement('div', {
          className: 'flex h-11 w-11 items-center justify-center rounded-full bg-bip-elevated border border-bip-border',
        }, [createIcon('<circle cx="12" cy="12" r="10" /><path d="M12 2a10 10 0 0 0-5.53 18.96" />', 'w-6 h-6')]),
        createElement('div', { className: 'min-w-0' }, [
          createElement('div', { className: 'font-display text-base font-extrabold text-bip-sand' }, [document.createTextNode(this.getViewTitle())]),
          createElement('div', { className: 'text-xs text-bip-muted' }, [document.createTextNode(this.getViewSubtitle())]),
        ]),
      ]));
      header.appendChild(createElement('div', { className: 'flex items-center gap-2' }));
    }
    stage.appendChild(header);

    const content = createElement('div', { className: 'main-stage-content' });

    if (this.view === 'dms') {
      if (!this.conversationView) {
        this.conversationView = new ConversationView({
          onConversationSelect: (conv) => {
            if (this.onSendMessage) this.onSendMessage;
          },
          onGroupSelect: null,
          onChannelSelect: null,
        });
      }
      content.appendChild(this.conversationView.render());
    } else if (this.view === 'groups') {
      if (!this.groupView) {
        this.groupView = new GroupView({
          onGroupSelect: (group) => { },
          onChannelSelect: (channel) => { },
          onConversationSelect: (conv) => { },
        });
      }
      content.appendChild(this.groupView.render());
    } else if (this.view === 'friends') {
      if (!this.friendshipView) {
        this.friendshipView = new FriendshipView({
          onBack: () => { },
        });
      }
      content.appendChild(this.friendshipView.render());
    } else if (this.view === 'invitations') {
      if (!this.groupInvitationView) {
        this.groupInvitationView = new GroupInvitationView({
          onInvitationAccepted: () => { },
          onBack: () => { },
        });
      }
      content.appendChild(this.groupInvitationView.render());
    } else if (this.view === 'notifications') {
      if (!this.notificationView) {
        this.notificationView = new NotificationView({
          onBack: () => { },
          currentUser: this.currentUser,
        });
      }
      content.appendChild(this.notificationView.render());
    } else if (this.view === 'settings') {
      if (!this.settingsView) {
        this.settingsView = new SettingsView({
          onBack: () => { },
          currentUser: this.currentUser,
        });
      }
      content.appendChild(this.settingsView.render());
    } else {
      content.appendChild(createEmptyState({
        title: 'Bem-vindo ao Bip Chat',
        message: 'Selecione uma seção na barra global para começar.',
        iconSvg: '<circle cx="12" cy="12" r="10" /><path d="M12 2a10 10 0 0 0-5.53 18.96" />',
      }));
    }

    stage.appendChild(content);
    this.element = stage;
    return stage;
  }

  getViewTitle() {
    const titles = {
      home: 'Bip Chat',
      dms: 'Conversas Privadas',
      groups: 'Grupos',
      friends: 'Amizades',
      notifications: 'Notificações',
      settings: 'Configurações',
    };
    return titles[this.view] || 'Bip Chat';
  }

  getViewSubtitle() {
    const subtitles = {
      home: 'Seus grupos e conversas estão a um clique de distância.',
      dms: 'Mensagens diretas com seus contatos.',
      groups: 'Comunidades e canais de texto.',
      friends: 'Sua rede de amizades.',
      notifications: 'Atividades e convites recentes.',
      settings: 'Preferências da sua conta.',
    };
    return subtitles[this.view] || '';
  }

  setView(view) {
    this.view = view;
    this.render();
  }

  setMessages(messages) {
    if (this.conversationView) {
      this.conversationView.refresh();
    }
  }

  setLoading(loading) {
    // Mantido para compatibilidade
  }

  updateCurrentUser(user) {
    this.currentUser = user;
    if (this.conversationView) this.conversationView.refresh();
    if (this.groupView) this.groupView.refresh();
    this.render();
  }

  destroy() {
    if (this.conversationView) this.conversationView.destroy();
    if (this.groupView) this.groupView.destroy();
    if (this.friendshipView) this.friendshipView.destroy();
    if (this.groupInvitationView) this.groupInvitationView.destroy();
    if (this.notificationView) this.notificationView.destroy();
    if (this.settingsView) this.settingsView.destroy();
  }
}
