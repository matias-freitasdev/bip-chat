// Bip Chat — View: Grupos e Canais
// Integra com GroupService, ChannelService e GroupInvitationService (REST).
// Exibe lista de grupos, detalhes, membros, canais, convites e gerenciamento respeitando permissões.

import { createElement, createIcon, createButton, createToast } from '../components/uiPrimitives.js';
import { groupService } from '../services/groupService.js';
import { channelService } from '../services/channelService.js';
import { groupInvitationService } from '../services/groupInvitationService.js';
import { friendshipService } from '../services/friendshipService.js';
import { authService } from '../core/authService.js';
import { soundManager } from '../core/soundManager.js';
import { escapeHtml } from '../components/uiPrimitives.js';

export class GroupView {
  constructor({ onGroupSelect, onChannelSelect, onConversationSelect }) {
    this.onGroupSelect = onGroupSelect;
    this.onChannelSelect = onChannelSelect;
    this.onConversationSelect = onConversationSelect;
    this.element = null;
    this.mode = 'list'; // 'list' | 'group' | 'members' | 'invitations'
    this.activeGroup = null;
    this.unsubscribe = null;
    this.channelUnsubscribe = null;
    this.invitationUnsubscribe = null;
    this.friendshipUnsubscribe = null;

    this._initServiceListeners();
  }

  _initServiceListeners() {
    this.unsubscribe = groupService.subscribe(() => {
      this.render();
    });
    this.channelUnsubscribe = channelService.subscribe(() => {
      this.render();
    });
    this.invitationUnsubscribe = groupInvitationService.subscribe(() => {
      this.render();
    });
    this.friendshipUnsubscribe = friendshipService.subscribe(() => {
      this.render();
    });
  }

  render() {
    const container = createElement('div', {
      className: 'group-view h-full flex flex-col bg-bip-void overflow-hidden',
    });

    if (this.mode === 'list') {
      container.appendChild(this.renderGroupsList());
    } else if (this.mode === 'members') {
      container.appendChild(this.renderMembers());
    } else if (this.mode === 'invitations') {
      container.appendChild(this.renderInvitations());
    } else {
      container.appendChild(this.renderGroupDetail());
    }

    this.element = container;
    return container;
  }

  renderGroupsList() {
    const container = createElement('div', {
      className: 'flex-1 flex flex-col overflow-hidden',
    });

    const header = createElement('div', {
      className: 'stage-header px-6 py-4 border-b border-bip-border flex-shrink-0',
    }, [
      createElement('div', { className: 'flex items-center gap-3' }, [
        createElement('div', {
          className: 'flex h-11 w-11 items-center justify-center rounded-full bg-bip-bark border border-bip-border',
        }, [createIcon('<path d="M12 2L2 7l10 5 10-5-10-5zM2 17l10 5 10-5M2 12l10 5 10-5" />', 'w-6 h-6 text-bip-clay')]),
        createElement('div', { className: 'min-w-0' }, [
          createElement('div', { className: 'font-display text-base font-extrabold text-bip-sand' }, [document.createTextNode('Grupos')]),
          createElement('div', { className: 'text-xs text-bip-muted' }, [document.createTextNode('Suas comunidades e canais de texto')]),
        ]),
      ]),
      createButton({
        label: '+ Novo grupo',
        variant: 'primary',
        icon: createIcon('<line x1="12" y1="5" x2="12" y2="19" /><line x1="5" y1="12" x2="19" y2="12" />', 'w-4 h-4'),
        onClick: () => { this.createGroup(); },
      }),
    ]);
    container.appendChild(header);

    const content = createElement('div', { className: 'flex-1 overflow-y-auto p-4' });
    const groups = groupService.getState().groups || [];

    if (groups.length === 0) {
      content.appendChild(createElement('div', { className: 'empty-state' }, [
        createIcon('<path d="M12 2L2 7l10 5 10-5-10-5zM2 17l10 5 10-5M2 12l10 5 10-5" />', 'w-12 h-12'),
        createElement('h3', { className: 'text-bip-sand font-bold text-lg mb-2' }, [document.createTextNode('Nenhum grupo')]),
        createElement('p', { className: 'text-bip-muted text-sm' }, [document.createTextNode('Crie um grupo ou aceite um convite.')]),
      ]));
    } else {
      groups.forEach((group) => {
        const userRole = groupService.userRole(group, authService.user?.id);
        const isOwner = userRole === 'OWNER';
        const item = createElement('div', {
          className: 'group-item cursor-pointer',
          onclick: () => { this.openGroup(group); soundManager.play('button-click'); },
        }, [
          createElement('div', {
            className: 'group-item-avatar',
            style: `color: ${group.image_url || '#C29E73'};`,
          }, [document.createTextNode(String(group.name).charAt(0).toUpperCase())]),
          createElement('div', { className: 'group-item-info' }, [
            createElement('span', { className: 'group-item-name' }, [document.createTextNode(escapeHtml(group.name))]),
            isOwner ? createElement('span', { className: 'badge badge-owner ml-2' }, [document.createTextNode('Owner')]) : null,
            createElement('span', { className: 'group-item-meta' }, [document.createTextNode(`${group.members ? group.members.length : 0} membro${group.members && group.members.length !== 1 ? 's' : ''}`)]),
          ]).filter(Boolean),
        ]);
        content.appendChild(item);
      });
    }

    container.appendChild(content);
    return container;
  }

  renderGroupDetail() {
    const container = createElement('div', { className: 'flex-1 flex flex-col overflow-hidden bg-bip-void' });
    const group = this.activeGroup;
    const userRole = groupService.userRole(group, authService.user?.id);
    const isOwner = userRole === 'OWNER';
    const isAdminOrOwner = userRole === 'OWNER' || userRole === 'ADMIN';

    const header = createElement('div', {
      className: 'stage-header px-6 py-4 border-b border-bip-border flex-shrink-0 flex items-center justify-between',
    }, [
      createElement('div', { className: 'flex items-center gap-3 cursor-pointer', onclick: () => { this.mode = 'list'; this.render(); } }, [
        createElement('div', { className: 'w-8' }, [createIcon('<polyline points="15 18 9 12 15 6" />', 'w-4 h-4 text-bip-muted')]),
        createElement('div', {
          className: 'flex h-11 w-11 items-center justify-center rounded-full bg-bip-bark border border-bip-border shrink-0',
          style: `color: ${group.image_url || '#C29E73'};`,
        }, [document.createTextNode(String(group.name).charAt(0).toUpperCase())]),
        createElement('div', { className: 'min-w-0' }, [
          createElement('div', { className: 'font-display text-base font-extrabold text-bip-sand truncate' }, [document.createTextNode(escapeHtml(group.name))]),
          createElement('div', { className: 'text-xs text-bip-muted truncate' }, [document.createTextNode(`${group.members ? group.members.length : 0} membros • ${userRole || 'membro'}`)]),
        ]),
      ]),
      createElement('div', { className: 'flex items-center gap-2' }, [
        isOwner && createButton({
          label: '+ Canal',
          variant: 'ghost',
          icon: createIcon('<line x1="12" y1="5" x2="12" y2="19" /><line x1="5" y1="12" x2="19" y2="12" />', 'w-4 h-4'),
          onClick: () => { this.createChannel(); },
        }),
        createButton({
          label: 'Membros',
          variant: 'ghost',
          icon: null,
          onClick: () => { this.setMode('members'); soundManager.play('button-click'); },
        }),
        createButton({
          label: 'Convites',
          variant: 'ghost',
          icon: null,
          onClick: () => { this.setMode('invitations'); soundManager.play('button-click'); },
        }),
      ]),
    ]);
    container.appendChild(header);

    const content = createElement('div', { className: 'flex-1 overflow-hidden' });

    const channelsSection = createElement('div', {
      className: 'w-96 border-r border-bip-border flex-shrink-0 flex flex-col bg-bip-surface',
    });
    const channelsTitle = createElement('div', {
      className: 'px-4 py-3 border-b border-bip-border',
    }, [
      createElement('span', { className: 'text-[10px] font-bold uppercase tracking-wider text-bip-muted' }, [document.createTextNode('Canais de texto')]),
    ]);
    channelsSection.appendChild(channelsTitle);

    const channelsList = createElement('div', { className: 'flex-1 overflow-y-auto p-2' });
    const channels = channelService.channels.get(group.id) || [];

    if (channels.length === 0) {
      channelsList.appendChild(createElement('div', { className: 'p-4 text-center' }, [
        createElement('p', { className: 'text-bip-muted text-sm' }, [document.createTextNode('Nenhum canal ainda')]),
        isOwner ? createButton({
          label: 'Criar primeiro canal',
          variant: 'ghost',
          onClick: () => { this.createChannel(); },
        }) : null,
      ]).filter(Boolean));
    } else {
      channels.forEach((channel) => {
        const isDefault = channel.is_default === true;
        const item = createElement('div', {
          className: 'sidebar-item cursor-pointer flex items-center gap-2 px-3 py-2 rounded-md',
          onclick: () => { this.selectChannel(channel); soundManager.play('button-click'); },
        }, [
          createElement('div', { className: 'channel-dot', style: `background: ${isDefault ? 'var(--bip-moss)' : 'var(--bip-muted)'}; opacity: ${isDefault ? 1 : 0.6};` }),
          createElement('span', { className: 'channel-name text-sm' }, [document.createTextNode(escapeHtml(channel.name))]),
          isDefault ? createElement('span', { className: 'text-[10px] text-bip-muted ml-auto' }, [document.createTextNode('geral')]) : null,
          isOwner && !isDefault ? createElement('div', { className: 'flex items-center gap-1 ml-2 opacity-0 group-hover:opacity-100' }, [
            createButton({
              label: '✏️',
              variant: 'ghost',
              icon: null,
              onClick: (e) => { e.stopPropagation(); this.renameChannel(channel); },
            }),
            createButton({
              label: '🗑️',
              variant: 'ghost',
              icon: null,
              onClick: (e) => { e.stopPropagation(); this.deleteChannel(channel); },
            }),
          ]) : null,
        ]);
        channelsList.appendChild(item);
      });
    }

    channelsSection.appendChild(channelsList);
    content.appendChild(channelsSection);

    const rightPanel = createElement('div', { className: 'flex-1 overflow-y-auto p-6' });

    const membersSection = createElement('div', { className: 'mb-6' });
    membersSection.appendChild(createElement('div', {
      className: 'px-2 mb-3',
    }, [
      createElement('span', { className: 'text-[10px] font-bold uppercase tracking-wider text-bip-muted' }, [document.createTextNode('Membros')]),
    ]));

    const membersList = createElement('div', { className: 'space-y-2' });
    (group.members || []).forEach((member) => {
      const memberIsOwner = member.role === 'OWNER';
      const memberIsAdmin = member.role === 'ADMIN';
      const canRemove = isOwner && !memberIsOwner;
      const canChangeRole = isOwner;
      const item = createElement('div', {
        className: 'flex items-center justify-between gap-2 px-3 py-2 rounded-md bg-bip-elevated',
      }, [
        createElement('div', { className: 'flex items-center gap-3' }, [
          createElement('div', {
            className: 'flex h-8 w-8 items-center justify-center rounded-full bg-bip-bark shrink-0',
            style: 'color: #C29E73;',
          }, [document.createTextNode(String(member.user_id).charAt(0))]),
          createElement('div', { className: 'min-w-0' }, [
            createElement('div', { className: 'text-sm text-bip-sand truncate' }, [document.createTextNode(`Usuário ${member.user_id}`)]),
            createElement('div', { className: 'text-xs text-bip-muted' }, [document.createTextNode(member.role)]),
          ]),
        ]),
        createElement('div', { className: 'flex items-center gap-1' }, [
          canRemove && createButton({
            label: 'Remover',
            variant: 'danger',
            icon: null,
            onClick: () => { this.removeMember(member.user_id); },
          }),
          canChangeRole && !memberIsOwner && createButton({
            label: memberIsAdmin ? 'Tornar Membro' : 'Tornar Admin',
            variant: 'ghost',
            icon: null,
            onClick: () => { this.changeRole(member.user_id, memberIsAdmin ? 'MEMBER' : 'ADMIN'); },
          }),
        ]).filter(Boolean),
      ]);
      membersList.appendChild(item);
    });
    membersSection.appendChild(membersList);
    rightPanel.appendChild(membersSection);

    const actionsSection = createElement('div', { className: 'space-y-2' });
    if (isAdminOrOwner) {
      actionsSection.appendChild(createButton({
        label: 'Sair do grupo',
        variant: 'danger',
        onClick: () => { this.leaveGroup(); },
      }));
    } else {
      actionsSection.appendChild(createButton({
        label: 'Sair do grupo',
        variant: 'ghost',
        onClick: () => { this.leaveGroup(); },
      }));
    }
    rightPanel.appendChild(actionsSection);

    content.appendChild(rightPanel);
    container.appendChild(content);
    return container;
  }

  renderMembers() {
    const container = createElement('div', {
      className: 'flex-1 flex flex-col overflow-hidden bg-bip-void',
    });

    const group = this.activeGroup;
    const userRole = groupService.userRole(group, authService.user?.id);
    const isOwner = userRole === 'OWNER';
    const isAdminOrOwner = userRole === 'OWNER' || userRole === 'ADMIN';

    const header = createElement('div', {
      className: 'stage-header px-6 py-4 border-b border-bip-border flex-shrink-0 flex items-center justify-between',
    }, [
      createElement('div', { className: 'flex items-center gap-3 cursor-pointer', onclick: () => { this.setMode('group'); soundManager.play('button-click'); } }, [
        createElement('div', { className: 'w-8' }, [createIcon('<polyline points="15 18 9 12 15 6" />', 'w-4 h-4 text-bip-muted')]),
        createElement('div', {
          className: 'flex h-11 w-11 items-center justify-center rounded-full bg-bip-bark border border-bip-border shrink-0',
          style: `color: ${group.image_url || '#C29E73'};`,
        }, [document.createTextNode(String(group.name).charAt(0).toUpperCase())]),
        createElement('div', { className: 'min-w-0' }, [
          createElement('div', { className: 'font-display text-base font-extrabold text-bip-sand truncate' }, [document.createTextNode(`Membros — ${escapeHtml(group.name)}`)]),
          createElement('div', { className: 'text-xs text-bip-muted truncate' }, [document.createTextNode(`${group.members ? group.members.length : 0} membros`)]),
        ]),
      ]),
      isAdminOrOwner && createButton({
        label: '+ Adicionar',
        variant: 'primary',
        icon: createIcon('<person-add />', 'w-4 h-4'),
        onClick: () => { this.addMemberUI(); },
      }),
    ]);
    container.appendChild(header);

    const content = createElement('div', { className: 'flex-1 overflow-y-auto p-4' });
    const members = group.members || [];

    if (members.length === 0) {
      content.appendChild(createElement('div', { className: 'empty-state' }, [
        createIcon('<path d="M12 4.354a4 4 0 110 5.294M15 21H3v-1a6 6 0 0112 0v1zm0 0h6v-1a6 6 0 00-9-5.197M13 7a4 4 0 11-8 0 4 4 0 018 0z" />', 'w-12 h-12'),
        createElement('h3', { className: 'text-bip-sand font-bold text-lg mb-2' }, [document.createTextNode('Nenhum membro')]),
        createElement('p', { className: 'text-bip-muted text-sm' }, [document.createTextNode('Os membros do grupo aparecerão aqui.')]),
      ]));
    } else {
      members.forEach((member) => {
        const memberIsOwner = member.role === 'OWNER';
        const memberIsAdmin = member.role === 'ADMIN';
        const canRemove = isOwner && !memberIsOwner;
        const canChangeRole = isOwner;
        const item = createElement('div', {
          className: 'flex items-center justify-between gap-2 px-3 py-2 rounded-md bg-bip-elevated mb-2',
        }, [
          createElement('div', { className: 'flex items-center gap-3' }, [
            createElement('div', {
              className: 'flex h-8 w-8 items-center justify-center rounded-full bg-bip-bark shrink-0',
              style: 'color: #C29E73;',
            }, [document.createTextNode(String(member.user_id).charAt(0))]),
            createElement('div', { className: 'min-w-0' }, [
              createElement('div', { className: 'text-sm text-bip-sand truncate' }, [document.createTextNode(`Usuário ${member.user_id}`)]),
              createElement('div', { className: 'text-xs text-bip-muted' }, [document.createTextNode(member.role)]),
            ]),
          ]),
          createElement('div', { className: 'flex items-center gap-1' }, [
            canRemove && createButton({
              label: 'Remover',
              variant: 'danger',
              icon: null,
              onClick: () => { this.removeMember(member.user_id); },
            }),
            canChangeRole && !memberIsOwner && createButton({
              label: memberIsAdmin ? 'Tornar Membro' : 'Tornar Admin',
              variant: 'ghost',
              icon: null,
              onClick: () => { this.changeRole(member.user_id, memberIsAdmin ? 'MEMBER' : 'ADMIN'); },
            }),
          ]).filter(Boolean),
        ]);
        content.appendChild(item);
      });
    }

    container.appendChild(content);
    return container;
  }

  renderInvitations() {
    const container = createElement('div', {
      className: 'flex-1 flex flex-col overflow-hidden bg-bip-void',
    });

    const group = this.activeGroup;
    const userRole = groupService.userRole(group, authService.user?.id);
    const isOwner = userRole === 'OWNER';
    const isAdminOrOwner = userRole === 'OWNER' || userRole === 'ADMIN';

    const header = createElement('div', {
      className: 'stage-header px-6 py-4 border-b border-bip-border flex-shrink-0 flex items-center justify-between',
    }, [
      createElement('div', { className: 'flex items-center gap-3 cursor-pointer', onclick: () => { this.setMode('group'); soundManager.play('button-click'); } }, [
        createElement('div', { className: 'w-8' }, [createIcon('<polyline points="15 18 9 12 15 6" />', 'w-4 h-4 text-bip-muted')]),
        createElement('div', {
          className: 'flex h-11 w-11 items-center justify-center rounded-full bg-bip-bark border border-bip-border shrink-0',
          style: `color: ${group.image_url || '#C29E73'};`,
        }, [document.createTextNode(String(group.name).charAt(0).toUpperCase())]),
        createElement('div', { className: 'min-w-0' }, [
          createElement('div', { className: 'font-display text-base font-extrabold text-bip-sand truncate' }, [document.createTextNode(`Convites — ${escapeHtml(group.name)}`)]),
          createElement('div', { className: 'text-xs text-bip-muted truncate' }, [document.createTextNode('Convites de grupo pendentes')]),
        ]),
      ]),
      isAdminOrOwner && createButton({
        label: '+ Enviar Convite',
        variant: 'primary',
        icon: createIcon('<path d="M18 17l-6 6m0 0l-6-6m6 6V10" />', 'w-4 h-4'),
        onClick: () => { this.sendInvitationUI(); },
      }),
    ]);
    container.appendChild(header);

    const content = createElement('div', { className: 'flex-1 overflow-y-auto p-4' });
    const invitations = groupInvitationService.getState().invitations || [];

    // Filtrar convites deste grupo apenas
    const groupInvites = invitations.filter((inv) => inv.group_id === group.id);

    if (groupInvites.length === 0) {
      content.appendChild(createElement('div', { className: 'empty-state' }, [
        createIcon('<path d="M12 2L2 7l10 5 10-5-10-5zM2 17l10 5 10-5M2 12l10 5 10-5" />', 'w-12 h-12'),
        createElement('h3', { className: 'text-bip-sand font-bold text-lg mb-2' }, [document.createTextNode('Nenhum convite pendente')]),
        createElement('p', { className: 'text-bip-muted text-sm' }, [document.createTextNode('Os convites enviados para este grupo aparecerão aqui.')]),
      ]));
    } else {
      groupInvites.forEach((inv) => {
        const item = createElement('div', {
          className: 'list-item mb-2',
        }, [
          createElement('div', {
            className: 'flex h-40 w-40 items-center justify-center rounded-full bg-bip-bark shrink-0',
            style: 'color: #C29E73;',
          }, [document.createTextNode(String(inv.invitee_id).charAt(0).toUpperCase())]),
          createElement('div', { className: 'min-w-0 flex-1' }, [
            createElement('div', { className: 'font-medium text-bip-sand truncate' }, [document.createTextNode(`Usuário ${inv.invitee_id}`)]),
            createElement('div', { className: 'text-xs text-bip-muted' }, [document.createTextNode(`Status: ${inv.status}`)]),
          ]),
          inv.status === 'pending' && isAdminOrOwner ? createButton({
            label: 'Excluir',
            variant: 'danger',
            icon: null,
            onClick: () => { this.deleteInvitation(inv.id); },
          }) : null,
        ]);
        content.appendChild(item);
      });
    }

    container.appendChild(content);
    return container;
  }

  setMode(mode) {
    this.mode = mode;
    this.render();
  }

  async createGroup() {
    const name = prompt('Nome do novo grupo:');
    if (!name || !name.trim()) return;
    try {
      const group = await groupService.createGroup({ name: name.trim() });
      this.openGroup(group);
      createToast({ message: 'Grupo criado com sucesso', type: 'success' });
    } catch (err) {
      createToast({ message: err.message || 'Erro ao criar grupo', type: 'error' });
    }
  }

  async openGroup(group) {
    this.activeGroup = group;
    groupService.setActiveGroup(group.id);
    this.mode = 'group';
    try {
      await channelService.listChannels(group.id);
    } catch (err) {
      createToast({ message: 'Erro ao carregar canais', type: 'error' });
    }
    this.render();

    if (this.onGroupSelect) {
      this.onGroupSelect(group);
    }
  }

  async createChannel() {
    if (!this.activeGroup) return;
    const name = prompt('Nome do novo canal:');
    if (!name || !name.trim()) return;
    try {
      await channelService.createChannel(this.activeGroup.id, { name: name.trim() });
      createToast({ message: 'Canal criado com sucesso', type: 'success' });
    } catch (err) {
      createToast({ message: err.message || 'Erro ao criar canal', type: 'error' });
    }
  }

  async renameChannel(channel) {
    const newName = prompt('Novo nome do canal:', channel.name);
    if (!newName || !newName.trim()) return;
    try {
      await channelService.updateChannel(channel.id, { name: newName.trim() });
      createToast({ message: 'Canal renomeado', type: 'success' });
    } catch (err) {
      createToast({ message: err.message || 'Erro ao renomear canal', type: 'error' });
    }
  }

  async deleteChannel(channel) {
    if (channel.is_default) {
      createToast({ message: 'O canal #geral não pode ser excluído', type: 'error' });
      return;
    }
    if (!confirm(`Excluir canal "#${channel.name}"?`)) return;
    try {
      await channelService.deleteChannel(channel.id);
      createToast({ message: 'Canal excluído', type: 'success' });
    } catch (err) {
      createToast({ message: err.message || 'Erro ao excluir canal', type: 'error' });
    }
  }

  async selectChannel(channel) {
    if (this.onChannelSelect) {
      this.onChannelSelect(channel);
    }
    if (this.onConversationSelect) {
      this.onConversationSelect({
        id: channel.conversation_id,
        other_username: `#${channel.name}`,
        other_user_id: null,
        group_id: channel.group_id,
        isChannel: true,
      });
    }
  }

  async addMemberUI() {
    const userIdStr = prompt('ID do usuário para adicionar ao grupo:');
    if (!userIdStr || !userIdStr.trim()) return;
    const userId = parseInt(userIdStr.trim(), 10);
    if (!userId || isNaN(userId)) {
      createToast({ message: 'ID de usuário inválido.', type: 'error' });
      return;
    }
    try {
      await groupService.addMember(this.activeGroup.id, userId);
      createToast({ message: 'Membro adicionado.', type: 'success' });
      this.render();
    } catch (err) {
      createToast({ message: err.message || 'Erro ao adicionar membro', type: 'error' });
    }
  }

  async removeMember(userId) {
    if (!this.activeGroup) return;
    if (!confirm('Remover este membro do grupo?')) return;
    try {
      await groupService.removeMember(this.activeGroup.id, userId);
      createToast({ message: 'Membro removido.', type: 'success' });
      this.render();
    } catch (err) {
      createToast({ message: err.message || 'Erro ao remover membro', type: 'error' });
    }
  }

  async changeRole(userId, role) {
    if (!this.activeGroup) return;
    try {
      await groupService.changeRole(this.activeGroup.id, userId, role);
      createToast({ message: 'Papel alterado.', type: 'success' });
      this.render();
    } catch (err) {
      createToast({ message: err.message || 'Erro ao alterar papel', type: 'error' });
    }
  }

  async leaveGroup() {
    if (!this.activeGroup) return;
    if (!confirm('Sair deste grupo?')) return;
    try {
      await groupService.leaveGroup(this.activeGroup.id);
      this.activeGroup = null;
      this.mode = 'list';
      createToast({ message: 'Você saiu do grupo.', type: 'info' });
      this.render();
    } catch (err) {
      createToast({ message: err.message || 'Erro ao sair do grupo', type: 'error' });
    }
  }

  async sendInvitationUI() {
    const userIdStr = prompt('ID do usuário para convidar:');
    if (!userIdStr || !userIdStr.trim()) return;
    const inviteeId = parseInt(userIdStr.trim(), 10);
    if (!inviteeId || isNaN(inviteeId)) {
      createToast({ message: 'ID de usuário inválido.', type: 'error' });
      return;
    }
    try {
      await groupInvitationService.createInvitation(this.activeGroup.id, inviteeId);
      createToast({ message: 'Convite enviado.', type: 'success' });
      this.render();
    } catch (err) {
      createToast({ message: err.message || 'Erro ao enviar convite', type: 'error' });
    }
  }

  async deleteInvitation(invitationId) {
    if (!confirm('Excluir este convite?')) return;
    try {
      await groupInvitationService.deleteInvitation(invitationId);
      createToast({ message: 'Convite excluído.', type: 'success' });
      this.render();
    } catch (err) {
      createToast({ message: err.message || 'Erro ao excluir convite', type: 'error' });
    }
  }

  destroy() {
    if (this.unsubscribe) this.unsubscribe();
    if (this.channelUnsubscribe) this.channelUnsubscribe();
    if (this.invitationUnsubscribe) this.invitationUnsubscribe();
    if (this.friendshipUnsubscribe) this.friendshipUnsubscribe();
  }

  mount(containerEl) {
    containerEl.innerHTML = '';
    containerEl.appendChild(this.render());
  }

  refresh() {
    this.render();
  }
}
