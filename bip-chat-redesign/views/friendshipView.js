// Bip Chat — View: Amizades e Solicitações
// Buscar usuários, enviar/aceitar/rejeitar/cancelar/remover amizades.

import { createElement, createIcon, createButton, createToast } from '../components/uiPrimitives.js';
import { friendshipService } from '../services/friendshipService.js';
import { authService } from '../core/authService.js';
import { soundManager } from '../core/soundManager.js';
import { escapeHtml } from '../components/uiPrimitives.js';

const STATUS_LABELS = {
  none: 'Não conectado',
  pending_sent: 'Solicitação enviada',
  pending_received: 'Solicitação recebida',
  accepted: 'Amigos',
};

export class FriendshipView {
  constructor({ onFriendSelect, onBack }) {
    this.onFriendSelect = onFriendSelect;
    this.onBack = onBack;
    this.element = null;
    this.mode = 'friends'; // 'friends' | 'search' | 'requests-received' | 'requests-sent'
    this.searchQuery = '';
    this.searchResults = [];
    this.unsubscribe = null;

    this._initServiceListeners();
  }

  _initServiceListeners() {
    this.unsubscribe = friendshipService.subscribe(() => {
      this.render();
    });
  }

  render() {
    const container = createElement('div', {
      className: 'friendship-view h-full flex flex-col bg-bip-void overflow-hidden',
    });

    // Header
    const header = createElement('div', {
      className: 'stage-header px-6 py-4 border-b border-bip-border flex-shrink-0 flex items-center justify-between',
    }, [
      createElement('div', { className: 'flex items-center gap-3 cursor-pointer', onclick: () => { if (this.onBack) this.onBack(); soundManager.play('button-click'); } }, [
        createElement('div', { className: 'w-8' }, [createIcon('<polyline points="15 18 9 12 15 6" />', 'w-4 h-4 text-bip-muted')]),
        createElement('div', { className: 'min-w-0' }, [
          createElement('div', { className: 'font-display text-base font-extrabold text-bip-sand truncate' }, [document.createTextNode(this.getSectionTitle())]),
          createElement('div', { className: 'text-xs text-bip-muted truncate' }, [document.createTextNode(this.getSectionSubtitle())]),
        ]),
      ]),
      this.mode === 'friends' ? createButton({
        label: '+ Adicionar',
        variant: 'primary',
        icon: createIcon('<line x1="12" y1="5" x2="12" y2="19" /><line x1="5" y1="12" x2="19" y2="12" />', 'w-4 h-4'),
        onClick: () => { this.setMode('search'); soundManager.play('button-click'); },
      }) : null,
    ]).filter(Boolean);
    container.appendChild(header);

    // Conteúdo
    const content = createElement('div', { className: 'flex-1 overflow-y-auto p-4' });

    if (this.mode === 'search') {
      content.appendChild(this.renderSearch());
    } else if (this.mode === 'requests-received') {
      content.appendChild(this.renderRequestsReceived());
    } else if (this.mode === 'requests-sent') {
      content.appendChild(this.renderRequestsSent());
    } else {
      content.appendChild(this.renderFriendsList());
    }

    container.appendChild(content);
    this.element = container;
    return container;
  }

  getSectionTitle() {
    const titles = {
      friends: 'Amigos',
      search: 'Buscar Usuários',
      'requests-received': 'Solicitações Recebidas',
      'requests-sent': 'Solicitações Enviadas',
    };
    return titles[this.mode] || 'Amizades';
  }

  getSectionSubtitle() {
    const subtitles = {
      friends: 'Sua lista de amizades aceitas.',
      search: 'Pesquise e envie solicitações de amizade.',
      'requests-received': 'Solicitações de amizade que você recebeu.',
      'requests-sent': 'Solicitações de amizade que você enviou.',
    };
    return subtitles[this.mode] || '';
  }

  setMode(mode) {
    this.mode = mode;
    this.render();
  }

  renderFriendsList() {
    const container = createElement('div', { className: 'space-y-2' });
    const friends = friendshipService.getState().friends || [];

    if (friends.length === 0) {
      container.appendChild(createElement('div', { className: 'empty-state' }, [
        createIcon('<path d="M17 21v-2a4 4 0 0 0-4-4H5a4 4 0 0 0-4 4v2" /><circle cx="9" cy="7" r="4" /><path d="M23 21v-2a4 4 0 0 0-3-3.87" /><path d="M16 3.13a4 4 0 0 1 0 7.75" />', 'w-12 h-12'),
        createElement('h3', { className: 'text-bip-sand font-bold text-lg mb-2' }, [document.createTextNode('Nenhum amigo ainda')]),
        createElement('p', { className: 'text-bip-muted text-sm' }, [document.createTextNode('Busque usuários e envie solicitações de amizade.')]),
      ]));
    } else {
      friends.forEach((friend) => {
        const otherUserId = friend.requester_id === authService.user?.id ? friend.addressee_id : friend.requester_id;
        const otherName = `Usuário ${otherUserId}`;
        const item = createElement('div', {
          className: 'list-item cursor-pointer',
          onclick: () => {
            if (this.onFriendSelect) this.onFriendSelect({ id: otherUserId, name: otherName, friendship: friend });
            soundManager.play('button-click');
          },
        }, [
          createElement('div', {
            className: 'flex h-40 w-40 items-center justify-center rounded-full bg-bip-bark shrink-0',
            style: 'color: #C29E73;',
          }, [document.createTextNode(String(otherName).charAt(0).toUpperCase())]),
          createElement('div', { className: 'min-w-0 flex-1' }, [
            createElement('div', { className: 'font-medium text-bip-sand truncate' }, [document.createTextNode(escapeHtml(otherName))]),
            createElement('div', { className: 'text-xs text-bip-muted' }, [document.createTextNode('Amigo desde ' + new Date(friend.updated_at).toLocaleDateString('pt-BR'))]),
          ]),
          createButton({
            label: 'Remover',
            variant: 'danger',
            icon: null,
            onClick: (e) => { e.stopPropagation(); this.removeFriend(friend.id); },
          }),
        ]);
        container.appendChild(item);
      });
    }

    return container;
  }

  renderSearch() {
    const container = createElement('div', { className: 'space-y-4' });

    // Campo de busca
    const searchContainer = createElement('div', { className: 'auth-field' });
    const input = createElement('input', {
      className: 'auth-field-input w-full pl-10',
      type: 'text',
      placeholder: 'Buscar usuário por nome ou e-mail...',
      value: this.searchQuery,
      oninput: (e) => {
        this.searchQuery = e.target.value;
        if (this.searchQuery.trim().length >= 2) {
          this.searchUsers();
        } else {
          this.searchResults = [];
          this.render();
        }
      },
    });
    searchContainer.appendChild(createElement('div', { className: 'auth-field-icon' }, [createIcon('<path d="M21 21l-6-6m2-4a7 7 0 11-14 0 7 7 0 0114 0z" />', 'w-5 h-5 text-bip-muted')]));
    searchContainer.appendChild(input);
    container.appendChild(searchContainer);

    // Resultados
    const resultsContainer = createElement('div', { className: 'space-y-2' });
    const results = this.searchResults || [];

    if (results.length === 0 && this.searchQuery.trim().length >= 2) {
      resultsContainer.appendChild(createElement('div', { className: 'empty-state' }, [
        createElement('h3', { className: 'text-bip-sand font-bold text-lg mb-2' }, [document.createTextNode('Nenhum usuário encontrado')]),
        createElement('p', { className: 'text-bip-muted text-sm' }, [document.createTextNode('Tente outro termo de busca.')]),
      ]));
    } else if (results.length > 0) {
      results.forEach((user) => {
        const status = friendshipService.getState().statusCache[user.id];
        const isFriend = status?.status === 'accepted';
        const isPendingSent = status?.status === 'pending_sent';
        const isPendingReceived = status?.status === 'pending_received';
        const item = createElement('div', {
          className: 'list-item cursor-pointer',
          onclick: () => {
            if (isFriend) {
              if (this.onFriendSelect) this.onFriendSelect({ id: user.id, name: user.username || user.email, friendship: null });
              soundManager.play('button-click');
            } else if (isPendingSent) {
              createToast({ message: 'Solicitação já enviada a este usuário.', type: 'info' });
            } else if (isPendingReceived) {
              // Mostrar aceitar/rejeitar - precisamos do friendship_id
              createToast({ message: 'Você tem uma solicitação pendente deste usuário.', type: 'info' });
            } else {
              this.sendRequest(user.id);
            }
          },
        }, [
          createElement('div', {
            className: 'flex h-40 w-40 items-center justify-center rounded-full bg-bip-bark shrink-0',
            style: 'color: #C29E73;',
          }, [document.createTextNode(String(user.username || user.email).charAt(0).toUpperCase())]),
          createElement('div', { className: 'min-w-0 flex-1' }, [
            createElement('div', { className: 'font-medium text-bip-sand truncate' }, [document.createTextNode(escapeHtml(user.username || user.email))]),
            createElement('div', { className: 'text-xs text-bip-muted' }, [document.createTextNode(isFriend ? 'Amigo' : isPendingSent ? 'Solicitação enviada' : isPendingReceived ? 'Solicitação recebida' : 'Usuário')]),
          ]),
          !isFriend && !isPendingSent && !isPendingReceived ? createButton({
            label: 'Adicionar',
            variant: 'primary',
            icon: null,
            onClick: (e) => { e.stopPropagation(); this.sendRequest(user.id); },
          }) : isPendingSent ? createButton({
            label: 'Cancelar',
            variant: 'ghost',
            icon: null,
            onClick: (e) => { e.stopPropagation(); this.cancelRequestByUserId(user.id); },
          }) : null,
        ]);
        resultsContainer.appendChild(item);
      });
    }

    container.appendChild(resultsContainer);
    return container;
  }

  async searchUsers() {
    if (!this.searchQuery || this.searchQuery.trim().length < 2) return;
    try {
      const results = await friendshipService.searchUsers(this.searchQuery);
      this.searchResults = Array.isArray(results) ? results : [];
      // Carregar status para cada resultado
      for (const user of this.searchResults) {
        try {
          await friendshipService.getStatus(user.id);
        } catch (_) {}
      }
      this.render();
    } catch (err) {
      createToast({ message: err.message || 'Erro ao buscar usuários', type: 'error' });
    }
  }

  async sendRequest(userId) {
    try {
      await friendshipService.sendRequest(userId);
      createToast({ message: 'Solicitação de amizade enviada.', type: 'success' });
      this.searchResults = this.searchResults.map((u) => u.id === userId ? { ...u, __pending: true } : u);
      this.render();
    } catch (err) {
      createToast({ message: err.message || 'Erro ao enviar solicitação', type: 'error' });
    }
  }

  async cancelRequestByUserId(userId) {
    const sent = friendshipService.getState().requestsSent || [];
    const request = sent.find((r) => r.addressee_id === userId);
    if (request) {
      try {
        await friendshipService.cancelRequest(request.id);
        createToast({ message: 'Solicitação cancelada.', type: 'success' });
      } catch (err) {
        createToast({ message: err.message || 'Erro ao cancelar solicitação', type: 'error' });
      }
    }
  }

  renderRequestsReceived() {
    const container = createElement('div', { className: 'space-y-2' });
    const requests = friendshipService.getState().requestsReceived || [];

    if (requests.length === 0) {
      container.appendChild(createElement('div', { className: 'empty-state' }, [
        createIcon('<path d="M21 15a2 2 0 0 1-2 2H7l-4 4V5a2 2 0 0 1 2-2h14a2 2 0 0 1 2 2z" />', 'w-12 h-12'),
        createElement('h3', { className: 'text-bip-sand font-bold text-lg mb-2' }, [document.createTextNode('Nenhuma solicitação recebida')]),
        createElement('p', { className: 'text-bip-muted text-sm' }, [document.createTextNode('As solicitações recebidas aparecerão aqui.')]),
      ]));
    } else {
      requests.forEach((req) => {
        const requesterId = req.requester_id;
        const item = createElement('div', {
          className: 'list-item',
        }, [
          createElement('div', {
            className: 'flex h-40 w-40 items-center justify-center rounded-full bg-bip-bark shrink-0',
            style: 'color: #C29E73;',
          }, [document.createTextNode(String(requesterId).charAt(0).toUpperCase())]),
          createElement('div', { className: 'min-w-0 flex-1' }, [
            createElement('div', { className: 'font-medium text-bip-sand truncate' }, [document.createTextNode(`Usuário ${requesterId}`)]),
            createElement('div', { className: 'text-xs text-bip-muted' }, [document.createTextNode('Solicitação de amizade')]),
          ]),
          createElement('div', { className: 'flex items-center gap-1' }, [
            createButton({
              label: 'Aceitar',
              variant: 'primary',
              icon: null,
              onClick: (e) => { e.stopPropagation(); this.acceptRequest(req.id); },
            }),
            createButton({
              label: 'Rejeitar',
              variant: 'danger',
              icon: null,
              onClick: (e) => { e.stopPropagation(); this.declineRequest(req.id); },
            }),
          ]),
        ]);
        container.appendChild(item);
      });
    }

    return container;
  }

  renderRequestsSent() {
    const container = createElement('div', { className: 'space-y-2' });
    const requests = friendshipService.getState().requestsSent || [];

    if (requests.length === 0) {
      container.appendChild(createElement('div', { className: 'empty-state' }, [
        createIcon('<path d="M21 15a2 2 0 0 1-2 2H7l-4 4V5a2 2 0 0 1 2-2h14a2 2 0 0 1 2 2z" />', 'w-12 h-12'),
        createElement('h3', { className: 'text-bip-sand font-bold text-lg mb-2' }, [document.createTextNode('Nenhuma solicitação enviada')]),
        createElement('p', { className: 'text-bip-muted text-sm' }, [document.createTextNode('Envie solicitações de amizade para outros usuários.')]),
      ]));
    } else {
      requests.forEach((req) => {
        const addresseeId = req.addressee_id;
        const item = createElement('div', {
          className: 'list-item',
        }, [
          createElement('div', {
            className: 'flex h-40 w-40 items-center justify-center rounded-full bg-bip-bark shrink-0',
            style: 'color: #C29E73;',
          }, [document.createTextNode(String(addresseeId).charAt(0).toUpperCase())]),
          createElement('div', { className: 'min-w-0 flex-1' }, [
            createElement('div', { className: 'font-medium text-bip-sand truncate' }, [document.createTextNode(`Usuário ${addresseeId}`)]),
            createElement('div', { className: 'text-xs text-bip-muted' }, [document.createTextNode('Solicitação pendente')]),
          ]),
          createButton({
            label: 'Cancelar',
            variant: 'danger',
            icon: null,
            onClick: (e) => { e.stopPropagation(); this.cancelRequest(req.id); },
          }),
        ]);
        container.appendChild(item);
      });
    }

    return container;
  }

  async acceptRequest(friendshipId) {
    try {
      await friendshipService.acceptRequest(friendshipId);
      createToast({ message: 'Solicitação aceita.', type: 'success' });
    } catch (err) {
      createToast({ message: err.message || 'Erro ao aceitar solicitação', type: 'error' });
    }
  }

  async declineRequest(friendshipId) {
    try {
      await friendshipService.declineRequest(friendshipId);
      createToast({ message: 'Solicitação rejeitada.', type: 'error' });
    } catch (err) {
      createToast({ message: err.message || 'Erro ao rejeitar solicitação', type: 'error' });
    }
  }

  async cancelRequest(friendshipId) {
    try {
      await friendshipService.cancelRequest(friendshipId);
      createToast({ message: 'Solicitação cancelada.', type: 'success' });
    } catch (err) {
      createToast({ message: err.message || 'Erro ao cancelar solicitação', type: 'error' });
    }
  }

  async removeFriend(friendshipId) {
    if (!confirm('Remover esta amizade?')) return;
    try {
      await friendshipService.removeFriendship(friendshipId);
      createToast({ message: 'Amizade removida.', type: 'success' });
    } catch (err) {
      createToast({ message: err.message || 'Erro ao remover amizade', type: 'error' });
    }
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
