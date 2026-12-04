// Bip Chat — View: Convites de Grupo
// Listar convites recebidos, aceitar/rejeitar/excluir, enviar convites.

import { createElement, createIcon, createButton, createToast } from '../components/uiPrimitives.js';
import { groupInvitationService } from '../services/groupInvitationService.js';
import { groupService } from '../services/groupService.js';
import { authService } from '../core/authService.js';
import { soundManager } from '../core/soundManager.js';
import { escapeHtml } from '../components/uiPrimitives.js';

export class GroupInvitationView {
  constructor({ onInvitationAccepted, onBack, currentGroupId }) {
    this.onInvitationAccepted = onInvitationAccepted;
    this.onBack = onBack;
    this.currentGroupId = currentGroupId;
    this.element = null;
    this.mode = 'pending'; // 'pending' | 'send'
    this.unsubscribe = null;

    this._initServiceListeners();
  }

  _initServiceListeners() {
    this.unsubscribe = groupInvitationService.subscribe(() => {
      this.render();
    });
  }

  render() {
    const container = createElement('div', {
      className: 'group-invitation-view h-full flex flex-col bg-bip-void overflow-hidden',
    });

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
      this.mode === 'pending' && this.currentGroupId ? createButton({
        label: '+ Convidar',
        variant: 'primary',
        icon: createIcon('<path d="M20 4H12.2c-1.1 0-2 .9-2 2v1.3c0 .3-.1.5-.3.7l-4.1 4.1c-.5.5-.5 1.3 0 1.8l2.7 2.7c.2.2.5.3.7.3V19c0 1.1.9 2 2 2h7.8c1.1 0 2-.9 2-2V6c0-1.1-.9-2-2-2z" />', 'w-4 h-4'),
        onClick: () => { this.setMode('send'); soundManager.play('button-click'); },
      }) : null,
    ]).filter(Boolean);
    container.appendChild(header);

    const content = createElement('div', { className: 'flex-1 overflow-y-auto p-4' });

    if (this.mode === 'send') {
      content.appendChild(this.renderSendInvitation());
    } else {
      content.appendChild(this.renderPendingInvitations());
    }

    container.appendChild(content);
    this.element = container;
    return container;
  }

  getSectionTitle() {
    return this.mode === 'send' ? 'Enviar Convite' : 'Convites Recebidos';
  }

  getSectionSubtitle() {
    return this.mode === 'send' ? 'Convide amigos para este grupo.' : 'Convites de grupo que você recebeu.';
  }

  setMode(mode) {
    this.mode = mode;
    this.render();
  }

  renderPendingInvitations() {
    const container = createElement('div', { className: 'space-y-2' });
    const invitations = groupInvitationService.getState().invitations || [];

    if (invitations.length === 0) {
      container.appendChild(createElement('div', { className: 'empty-state' }, [
        createIcon('<path d="M12 2L2 7l10 5 10-5-10-5zM2 17l10 5 10-5M2 12l10 5 10-5" />', 'w-12 h-12'),
        createElement('h3', { className: 'text-bip-sand font-bold text-lg mb-2' }, [document.createTextNode('Nenhum convite recebido')]),
        createElement('p', { className: 'text-bip-muted text-sm' }, [document.createTextNode('Os convites de grupo aparecerão aqui.')]),
      ]));
    } else {
      invitations.forEach((inv) => {
        const isAcceptable = inv.status === 'pending';
        const item = createElement('div', {
          className: 'list-item',
        }, [
          createElement('div', {
            className: 'flex h-40 w-40 items-center justify-center rounded-full bg-bip-bark shrink-0',
            style: 'color: #C29E73;',
          }, [document.createTextNode(String(inv.group_id).charAt(0).toUpperCase())]),
          createElement('div', { className: 'min-w-0 flex-1' }, [
            createElement('div', { className: 'font-medium text-bip-sand truncate' }, [document.createTextNode(`Grupo ${String(inv.group_id).slice(0, 8)}`)]),
            createElement('div', { className: 'text-xs text-bip-muted' }, [document.createTextNode(`De: Usuário ${inv.inviter_id} • ${inv.status === 'pending' ? 'Pendente' : inv.status}`)]),
          ]),
          isAcceptable ? createElement('div', { className: 'flex items-center gap-1' }, [
            createButton({
              label: 'Aceitar',
              variant: 'primary',
              icon: null,
              onClick: (e) => { e.stopPropagation(); this.respondInvitation(inv.id, true); },
            }),
            createButton({
              label: 'Rejeitar',
              variant: 'danger',
              icon: null,
              onClick: (e) => { e.stopPropagation(); this.respondInvitation(inv.id, false); },
            }),
          ]) : createElement('span', { className: 'text-xs text-bip-muted' }, [document.createTextNode(inv.status === 'accepted' ? 'Aceito' : 'Rejeitado')]),
        ]);
        container.appendChild(item);
      });
    }

    return container;
  }

  renderSendInvitation() {
    const container = createElement('div', { className: 'space-y-4' });

    const inputContainer = createElement('div', { className: 'auth-field' });
    const input = createElement('input', {
      className: 'auth-field-input w-full pl-10',
      type: 'text',
      placeholder: 'ID do usuário para convidar...',
    });
    inputContainer.appendChild(createElement('div', { className: 'auth-field-icon' }, [createIcon('<path d="M18 17l-6 6m0 0l-6-6m6 6V10" />', 'w-5 h-5 text-bip-muted')]));
    inputContainer.appendChild(input);
    container.appendChild(inputContainer);

    const sendBtn = createButton({
      label: 'Enviar Convite',
      variant: 'primary',
      icon: null,
      onClick: async () => {
        const inviteeId = parseInt(input.value.trim(), 10);
        if (!inviteeId || isNaN(inviteeId)) {
          createToast({ message: 'Informe um ID de usuário válido.', type: 'error' });
          return;
        }
        try {
          await groupInvitationService.createInvitation(this.currentGroupId, inviteeId);
          createToast({ message: 'Convite enviado.', type: 'success' });
          input.value = '';
          this.setMode('pending');
        } catch (err) {
          createToast({ message: err.message || 'Erro ao enviar convite', type: 'error' });
        }
      },
    });
    container.appendChild(sendBtn);

    const backBtn = createButton({
      label: 'Voltar',
      variant: 'ghost',
      icon: null,
      onClick: () => { this.setMode('pending'); soundManager.play('button-click'); },
    });
    container.appendChild(backBtn);

    return container;
  }

  async respondInvitation(invitationId, accept) {
    try {
      await groupInvitationService.respondInvitation(invitationId, accept);
      createToast({ message: accept ? 'Convite aceito.' : 'Convite rejeitado.', type: accept ? 'success' : 'info' });
      if (accept && this.onInvitationAccepted) {
        this.onInvitationAccepted();
      }
    } catch (err) {
      createToast({ message: err.message || 'Erro ao responder convite', type: 'error' });
    }
  }

  async deleteInvitation(invitationId) {
    try {
      await groupInvitationService.deleteInvitation(invitationId);
      createToast({ message: 'Convite excluído.', type: 'success' });
    } catch (err) {
      createToast({ message: err.message || 'Erro ao excluir convite', type: 'error' });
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
