// Bip Chat — View: Conversas Privadas e Mensagens
// Integra com ConversationService (REST) e WsClient (tempo real).
// Exibe lista de conversas, histórico, envio e recebimento em tempo real.

import { createElement, createIcon, createButton, createToast } from '../components/uiPrimitives.js';
import { conversationService } from '../services/conversationService.js';
import { authService } from '../core/authService.js';
import { soundManager } from '../core/soundManager.js';
import { escapeHtml } from '../components/uiPrimitives.js';

export class ConversationView {
  constructor({ onConversationSelect, onGroupSelect, onChannelSelect }) {
    this.onConversationSelect = onConversationSelect;
    this.onGroupSelect = onGroupSelect;
    this.onChannelSelect = onChannelSelect;
    this.element = null;
    this.mode = 'list'; // 'list' | 'chat'
    this.activeConversationId = null;
    this.activeConversation = null;
    this.unsubscribe = null;

    this._initServiceListeners();
  }

  _initServiceListeners() {
    this.unsubscribe = conversationService.subscribe((state) => {
      this.activeConversationId = state.activeConversationId;
      this.render();
    });
  }

  render() {
    const container = createElement('div', {
      className: 'conversation-view h-full flex flex-col bg-bip-void',
    });

    if (this.mode === 'list') {
      container.appendChild(this.renderList());
    } else {
      container.appendChild(this.renderChat());
    }

    this.element = container;
    return container;
  }

  renderList() {
    const container = createElement('div', {
      className: 'flex-1 flex flex-col overflow-hidden',
    });

    // Header
    const header = createElement('div', {
      className: 'stage-header px-6 py-4 border-b border-bip-border flex-shrink-0',
    }, [
      createElement('div', { className: 'flex items-center gap-3' }, [
        createElement('div', {
          className: 'flex h-11 w-11 items-center justify-center rounded-full bg-bip-bark border border-bip-border',
        }, [createIcon('<path d="M21 15a2 2 0 0 1-2 2H7l-4 4V5a2 2 0 0 1 2-2h14a2 2 0 0 1 2 2z" />', 'w-6 h-6 text-bip-clay')]),
        createElement('div', { className: 'min-w-0' }, [
          createElement('div', { className: 'font-display text-base font-extrabold text-bip-sand' }, [document.createTextNode('Conversas Privadas')]),
          createElement('div', { className: 'text-xs text-bip-muted' }, [document.createTextNode('Suas mensagens diretas')]),
        ]),
      ]),
    ]);
    container.appendChild(header);

    // Conteúdo
    const content = createElement('div', {
      className: 'flex-1 overflow-y-auto p-4',
    });

    const conversations = conversationService.getState().conversations || [];

    if (conversations.length === 0) {
      content.appendChild(createElement('div', {
        className: 'empty-state',
      }, [
        createIcon('<path d="M21 15a2 2 0 0 1-2 2H7l-4 4V5a2 2 0 0 1 2-2h14a2 2 0 0 1 2 2z" />', 'w-12 h-12'),
        createElement('h3', { className: 'text-bip-sand font-bold text-lg mb-2' }, [document.createTextNode('Nenhuma conversa ainda')]),
        createElement('p', { className: 'text-bip-muted text-sm' }, [document.createTextNode('Inicie uma conversa com um amigo.')]),
      ]));
    } else {
      conversations.forEach((conv) => {
        const isActive = this.activeConversationId === conv.id;
        const item = createElement('div', {
          className: `conversation-item ${isActive ? 'conversation-item-active' : ''}`,
          onclick: () => {
            this.openConversation(conv);
            soundManager.play('button-click');
          },
        }, [
          createElement('div', {
            className: 'flex h-44 w-44 items-center justify-center rounded-full bg-bip-bark shrink-0',
            style: `color: #C29E73;`,
          }, [document.createTextNode(String(conv.other_username || 'U').charAt(0).toUpperCase())]),
          createElement('div', { className: 'min-w-0 flex-1' }, [
            createElement('div', { className: 'font-medium text-bip-sand truncate' }, [document.createTextNode(escapeHtml(conv.other_username || 'Usuário'))]),
            conv.last_message_content ? createElement('div', {
              className: 'text-xs text-bip-muted truncate',
            }, [document.createTextNode(escapeHtml(conv.last_message_content))]) : null,
          ]),
          conv.last_message_created_at ? createElement('div', {
            className: 'text-xs text-bip-muted',
          }, [document.createTextNode(new Date(conv.last_message_created_at).toLocaleTimeString('pt-BR', { hour: '2-digit', minute: '2-digit' }))]) : null,
        ]).filter(Boolean);
        content.appendChild(item);
      });
    }

    container.appendChild(content);
    return container;
  }

  renderChat() {
    const container = createElement('div', {
      className: 'flex-1 flex flex-col overflow-hidden bg-bip-void',
    });

    // Header da conversa
    const conv = this.activeConversation;
    const otherName = conv?.other_username || 'Conversa';
    const header = createElement('div', {
      className: 'stage-header px-6 py-4 border-b border-bip-border flex-shrink-0 flex items-center justify-between',
    }, [
      createElement('div', { className: 'flex items-center gap-3 cursor-pointer', onclick: () => { this.mode = 'list'; this.render(); } }, [
        createElement('div', { className: 'w-8' }, [createIcon('<polyline points="15 18 9 12 15 6" />', 'w-4 h-4 text-bip-muted')]),
        createElement('div', {
          className: 'flex h-11 w-11 items-center justify-center rounded-full bg-bip-bark border border-bip-border shrink-0',
          style: `color: #C29E73;`,
        }, [document.createTextNode(String(otherName).charAt(0).toUpperCase())]),
        createElement('div', { className: 'min-w-0' }, [
          createElement('div', { className: 'font-display text-base font-extrabold text-bip-sand truncate' }, [document.createTextNode(escapeHtml(otherName))]),
          createElement('div', { className: 'text-xs text-bip-muted truncate' }, [document.createTextNode('Conversa privada')]),
        ]),
      ]),
      createElement('div', { className: 'flex items-center gap-2' }, [
        this._renderWsStatusBadge(),
      ]),
    ]);
    container.appendChild(header);

    // Área de mensagens
    const messagesArea = createElement('div', {
      className: 'flex-1 overflow-y-auto p-6',
    });

    const state = conversationService.getState();
    const messages = state.messages || [];

    if (messages.length === 0) {
      messagesArea.appendChild(createElement('div', {
        className: 'empty-state',
      }, [
        createIcon('<path d="M21 15a2 2 0 0 1-2 2H7l-4 4V5a2 2 0 0 1 2-2h14a2 2 0 0 1 2 2z" />', 'w-12 h-12'),
        createElement('h3', { className: 'text-bip-sand font-bold text-lg mb-2' }, [document.createTextNode('Nenhuma mensagem ainda')]),
        createElement('p', { className: 'text-bip-muted text-sm' }, [document.createTextNode('Envie uma mensagem para iniciar a conversa.')]),
      ]));
    } else {
      const currentUserId = authService.user?.id;
      messages.forEach((msg) => {
        const isOwn = String(msg.sender_id) === String(currentUserId);
        messagesArea.appendChild(this.renderMessage(msg, isOwn));
      });
      messagesArea.scrollTop = messagesArea.scrollHeight;
    }

    container.appendChild(messagesArea);

    // Compositor
    const composer = createElement('div', {
      className: 'message-composer border-t border-bip-border bg-bip-surface flex-shrink-0',
    }, [
      createElement('div', { className: 'composer-wrapper' }, [
        createElement('textarea', {
          className: 'composer-input w-full pl-10',
          placeholder: 'Escreva uma mensagem...',
          rows: '1',
        }),
        createButton({
          label: 'Enviar',
          variant: 'primary',
          onClick: () => {
            const textarea = composer.querySelector('textarea');
            const content = textarea.value.trim();
            if (!content) return;
            this.sendMessage(content);
            textarea.value = '';
            textarea.style.height = 'auto';
          },
        }),
      ]),
    ]);
    container.appendChild(composer);

    return container;
  }

  _renderWsStatusBadge() {
    const state = conversationService.getState();
    const connected = state.wsConnected;
    const badge = createElement('div', {
      className: `flex items-center gap-1 px-2 py-1 rounded-full ${connected ? 'bg-bip-moss/20 border border-bip-moss/50 text-bip-moss' : 'bg-bip-border/20 border border-bip-border/50 text-bip-muted'}`,
      style: 'font-size: 0.7rem; font-weight: 600;',
    }, [
      createElement('div', {
        className: `w-2 h-2 rounded-full ${connected ? 'bg-bip-moss' : 'bg-bip-muted'} animate-${connected ? 'bip-pulse' : ''}`,
      }),
      createElement('span', {}, [document.createTextNode(connected ? 'Conectado' : 'Desconectado')]),
    ]);
    return badge;
  }

  renderMessage(msg, isOwn) {
    const wrapper = createElement('div', {
      className: `message ${isOwn ? 'message-own' : 'message-other'}`,
    });

    if (!isOwn) {
      wrapper.appendChild(createElement('div', {
        className: 'message-avatar shrink-0',
        style: 'width: 32px; height: 32px; border-radius: 9999px; background: var(--bip-bark); display: flex; align-items: center; justify-content: center; font-weight: 700; font-size: 0.75rem; color: var(--bip-clay);',
      }, [document.createTextNode(String(msg.sender_id).charAt(0))]));
    }

    const time = msg.created_at ? new Date(msg.created_at).toLocaleTimeString('pt-BR', { hour: '2-digit', minute: '2-digit' }) : '';
    wrapper.appendChild(createElement('div', {
      className: 'message-bubble',
    }, [
      createElement('div', { className: 'text-sm text-bip-sand' }, [document.createTextNode(escapeHtml(msg.content))]),
      createElement('div', { className: 'message-time' }, [document.createTextNode(time)]),
    ]));

    return wrapper;
  }

  async openConversation(conv) {
    this.activeConversation = conv;
    this.activeConversationId = conv.id;
    this.mode = 'chat';

    // Carregar histórico
    try {
      await conversationService.loadMessages(conv.id, 50, 0);
    } catch (err) {
      createToast({ message: 'Erro ao carregar histórico', type: 'error' });
    }

    // Conectar WebSocket
    conversationService.connectWebSocket(
      conv.id,
      (msg) => {
        // Mensagem recebida em tempo real - já é adicionada pelo service
        soundManager.play('message-received');
      },
      (err) => {
        createToast({ message: err.message || 'Erro WebSocket', type: 'error' });
      },
      (status) => {
        this.render();
      }
    );

    conversationService.setActiveConversation(conv.id);
    this.render();

    if (this.onConversationSelect) {
      this.onConversationSelect(conv);
    }
  }

  async sendMessage(content) {
    if (!this.activeConversationId) return;
    try {
      const result = await conversationService.sendMessage(this.activeConversationId, content);
      soundManager.play('message-sent');
    } catch (err) {
      createToast({ message: err.message || 'Erro ao enviar mensagem', type: 'error' });
    }
  }

  selectConversation(conv) {
    this.openConversation(conv);
  }

  destroy() {
    if (this.unsubscribe) this.unsubscribe();
    if (this.activeConversationId) {
      conversationService.disconnectWebSocket(this.activeConversationId);
    }
  }

  mount(containerEl) {
    containerEl.innerHTML = '';
    containerEl.appendChild(this.render());
  }

  refresh() {
    this.render();
  }
}
