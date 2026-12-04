// Bip Chat — Componentes: Sidebar Contextual
// Segunda barra lateral cujo conteúdo muda conforme a seção selecionada.
// Integração real com GroupService e ChannelService.

import { createElement, createIcon, createAvatar, createBadge, createListItem, createEmptyState } from './uiPrimitives.js';
import { isOwner, isAdminOrOwner, isMember, canManageChannels, isDefaultChannel, getUserRole } from '../core/permissions.js';
import { groupService } from '../services/groupService.js';
import { channelService } from '../services/channelService.js';
import { authService } from '../core/authService.js';

export class ContextSidebar {
  constructor({ onGroupSelect, onChannelSelect, onDmSelect, onFriendSelect, onCreateGroup, onCreateChannel, currentUser }) {
    this.onGroupSelect = onGroupSelect;
    this.onChannelSelect = onChannelSelect;
    this.onDmSelect = onDmSelect;
    this.onFriendSelect = onFriendSelect;
    this.onCreateGroup = onCreateGroup;
    this.onCreateChannel = onCreateChannel;
    this.currentUser = currentUser;
    this.element = null;
    this.section = 'home';
    this.groups = [];
    this.channels = [];
    this.dms = [];
    this.friends = [];
    this.activeGroupId = null;
    this.activeChannelId = null;
    this.activeDmId = null;
    this._groupUnsubscribe = null;
    this._channelUnsubscribe = null;
  }

  render() {
    const sidebar = createElement('aside', {
      id: 'contextSidebar',
      className: 'context-sidebar',
    });

    const header = createElement('div', {
      className: 'section-header',
    }, [document.createTextNode(this.getSectionTitle())]);
    sidebar.appendChild(header);

    const content = createElement('div', {
      className: 'flex-1 overflow-y-auto p-2',
    });

    if (this.section === 'groups') {
      content.appendChild(this.renderGroupsSection());
    } else if (this.section === 'dms') {
      content.appendChild(this.renderDmsSection());
    } else if (this.section === 'friends') {
      content.appendChild(this.renderFriendsSection());
    } else if (this.section === 'home') {
      content.appendChild(this.renderHomeSection());
    } else {
      content.appendChild(createEmptyState({
        title: 'Seção em construção',
        message: 'Esta área será desenvolvida nos próximos blocos.',
      }));
    }

    sidebar.appendChild(content);
    this.element = sidebar;
    return sidebar;
  }

  getSectionTitle() {
    const titles = {
      home: 'Início',
      dms: 'Conversas Privadas',
      groups: 'Grupos e Canais',
      friends: 'Amizades',
      notifications: 'Notificações',
      settings: 'Configurações',
    };
    return titles[this.section] || 'Seção';
  }

  renderHomeSection() {
    return createEmptyState({
      title: 'Bem-vindo ao Bip Chat',
      message: 'Selecione uma seção na barra global para começar.',
      iconSvg: '<circle cx="12" cy="12" r="10" /><path d="M12 2a10 10 0 0 0-5.53 18.96" />',
    });
  }

  async renderGroupsSection() {
    const container = createElement('div', { className: 'space-y-2' });

    const groupsTitle = createElement('div', {
      className: 'px-2 mb-2',
    }, [
      createElement('span', {
        className: 'text-[10px] font-bold uppercase tracking-wider text-bip-muted',
      }, [document.createTextNode('Seus grupos')]),
    ]);
    container.appendChild(groupsTitle);

    // Carregar grupos se ainda não houver
    if (this.groups.length === 0) {
      try {
        this.groups = await groupService.listGroups();
      } catch (_) {}
    }

    if (this.groups.length === 0) {
      container.appendChild(createEmptyState({
        title: 'Nenhum grupo',
        message: 'Você ainda não participa de nenhum grupo.',
      }));
    } else {
      this.groups.forEach((group) => {
        const isSelected = this.activeGroupId === group.id;
        const userRole = getUserRole(group, this.currentUser?.id);
        const isOwner = userRole === 'OWNER';

        const item = createElement('div', {
          className: `group-item ${isSelected ? 'group-item-active' : ''}`,
          onclick: () => {
            this.setActiveGroup(group.id);
            if (this.onGroupSelect) this.onGroupSelect(group);
            this._loadChannels(group.id);
          },
        }, [
          createElement('div', {
            className: 'group-item-avatar',
            style: `color: ${group.image_url || '#C29E73'};`,
          }, [document.createTextNode(String(group.name).charAt(0).toUpperCase())]),
          createElement('div', { className: 'group-item-info' }, [
            createElement('span', { className: 'group-item-name' }, [document.createTextNode(escapeHtml(group.name))]),
            isOwner ? createBadge({ text: 'Owner', variant: 'owner' }) : null,
            createElement('span', { className: 'group-item-meta' }, [document.createTextNode(`${group.members ? group.members.length : 0} membro${group.members && group.members.length !== 1 ? 's' : ''}`)]),
          ]).filter(Boolean),
        ]);
        container.appendChild(item);
      });
    }

    const createBtn = createElement('div', { className: 'mt-3 px-2' }, [
      createButton({
        label: '+ Novo grupo',
        variant: 'ghost',
        icon: createIcon('<path d="M12 2L2 7l10 5 10-5-10-5z" />', 'w-4 h-4'),
        onClick: () => {
          if (this.onCreateGroup) this.onCreateGroup();
        },
      }),
    ]);
    container.appendChild(createBtn);

    sidebar.appendChild(container);
    return container;
  }

  async _loadChannels(groupId) {
    if (!groupId) return;
    try {
      const channels = await channelService.listChannels(groupId);
      this.channels = channels;
    } catch (_) {
      this.channels = [];
    }
  }

  renderChannelsSection(group) {
    if (!group) return createEmptyState({ title: 'Selecione um grupo', message: 'Escolha um grupo para ver seus canais.' });

    const container = createElement('div', { className: 'space-y-2' });

    const channelsTitle = createElement('div', {
      className: 'px-2 mb-2',
    }, [
      createElement('span', {
        className: 'text-[10px] font-bold uppercase tracking-wider text-bip-muted',
      }, [document.createTextNode('Canais de texto')]),
    ]);
    container.appendChild(channelsTitle);

    const channels = this.channels || [];
    if (channels.length === 0) {
      container.appendChild(createEmptyState({
        title: 'Nenhum canal',
        message: 'Este grupo ainda não tem canais de texto.',
      }));
    } else {
      channels.forEach((channel) => {
        const isSelected = this.activeChannelId === channel.id;
        const isDefault = isDefaultChannel(channel);

        const item = createElement('div', {
          className: `sidebar-item ${isSelected ? 'sidebar-item-active' : ''} ${isDefault ? 'sidebar-item-default' : 'sidebar-item-channel'}`,
          onclick: () => {
            this.setActiveChannel(channel.id);
            if (this.onChannelSelect) this.onChannelSelect(channel);
          },
        }, [
          createElement('div', { className: 'channel-dot' }),
          createElement('span', {
            className: `channel-name ${isDefault ? 'channel-name-default' : ''}`,
          }, [document.createTextNode(escapeHtml(channel.name))]),
          isOwner(group, this.currentUser?.id) && !isDefault ? createElement('div', {
            className: 'flex items-center gap-1 ml-auto opacity-0 group-hover:opacity-100 transition',
          }, [
            createButton({
              label: '✏️',
              variant: 'ghost',
              icon: null,
              onClick: (e) => {
                e.stopPropagation();
                const newName = prompt('Novo nome do canal:', channel.name);
                if (newName && newName.trim()) {
                  // Integração futura: channelApi.update(channel.id, { name: newName.trim() })
                }
              },
            }),
            createButton({
              label: '🗑️',
              variant: 'ghost',
              icon: null,
              onClick: (e) => {
                e.stopPropagation();
                if (confirm(`Excluir canal "#${channel.name}"?`)) {
                  // Integração futura: channelApi.delete(channel.id)
                }
              },
            }),
          ]) : null,
        ]).filter(Boolean);
        container.appendChild(item);
      });
    }

    if (isOwner(group, this.currentUser?.id)) {
      container.appendChild(createElement('div', {
        className: 'mt-2 pt-2 border-t border-bip-border/50 px-2',
      }, [
        createButton({
          label: '+ Novo canal',
          variant: 'ghost',
          icon: createIcon('<line x1="12" y1="5" x2="12" y2="19" /><line x1="5" y1="12" x2="19" y2="12" />', 'w-4 h-4'),
          onClick: () => {
            if (this.onCreateChannel) this.onCreateChannel(group);
          },
        }),
      ]));
    }

    return container;
  }

  renderDmsSection() {
    const container = createElement('div', { className: 'space-y-2' });
    const title = createElement('div', {
      className: 'px-2 mb-2',
    }, [
      createElement('span', {
        className: 'text-[10px] font-bold uppercase tracking-wider text-bip-muted',
      }, [document.createTextNode('Conversas privadas')]),
    ]);
    container.appendChild(title);

    if (this.dms.length === 0) {
      container.appendChild(createEmptyState({
        title: 'Nenhuma conversa privada',
        message: 'Suas conversas diretas aparecerão aqui.',
      }));
    } else {
      this.dms.forEach((dm) => {
        const isSelected = this.activeDmId === dm.id;
        const item = createListItem({
          label: escapeHtml(dm.other_username || `Usuário ${dm.other_user_id}`),
          active: isSelected,
          onClick: () => {
            if (this.onDmSelect) this.onDmSelect(dm);
          },
          leadingAvatar: createAvatar({ label: dm.other_username || 'U', size: 32 }),
        });
        container.appendChild(item);
      });
    }
    return container;
  }

  renderFriendsSection() {
    const container = createElement('div', { className: 'space-y-2' });
    const title = createElement('div', {
      className: 'px-2 mb-2',
    }, [
      createElement('span', {
        className: 'text-[10px] font-bold uppercase tracking-wider text-bip-muted',
      }, [document.createTextNode('Amigos')]),
    ]);
    container.appendChild(title);

    if (this.friends.length === 0) {
      container.appendChild(createEmptyState({
        title: 'Nenhum amigo',
        message: 'Sua lista de amigos está vazia.',
      }));
    } else {
      this.friends.forEach((friend) => {
        const item = createListItem({
          label: escapeHtml(friend.name || `Usuário ${friend.id}`),
          active: false,
          onClick: () => {
            if (this.onFriendSelect) this.onFriendSelect(friend);
          },
          leadingAvatar: createAvatar({ label: friend.name || 'U', size: 32 }),
        });
        container.appendChild(item);
      });
    }
    return container;
  }

  setSection(section) {
    this.section = section;
    this.render();
  }

  setGroups(groups) {
    this.groups = groups;
    this.render();
  }

  setActiveGroup(groupId) {
    this.activeGroupId = groupId;
    this.render();
  }

  setActiveChannel(channelId) {
    this.activeChannelId = channelId;
    this.render();
  }

  setActiveDmId(dmId) {
    this.activeDmId = dmId;
    this.render();
  }

  updateCurrentUser(user) {
    this.currentUser = user;
    this.render();
  }
}

function escapeHtml(text) {
  if (!text) return '';
  const div = document.createElement('div');
  div.textContent = String(text);
  return div.innerHTML;
}

function createButton({ label, onClick, variant = 'ghost', icon = null }) {
  const btn = document.createElement('button');
  btn.className = `btn-base btn-${variant}`;
  btn.type = 'button';
  if (icon) btn.appendChild(icon);
  if (label) btn.appendChild(document.createTextNode(label));
  if (onClick) btn.addEventListener('click', onClick);
  return btn;
}
