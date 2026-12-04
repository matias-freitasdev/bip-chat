// Bip Chat — Componentes: Barra Global (Rail)
// Navegação vertical lateral entre as seções principais do app.
// Referência: Discord (organização), sem copiar identidade visual.

import { createElement, createIcon, createButton } from './uiPrimitives.js';

const NAV_ITEMS = [
  { id: 'home', label: 'Início', icon: '<circle cx="12" cy="12" r="10" /><path d="M12 2a10 10 0 0 0-5.53 18.96" />' },
  { id: 'dms', label: 'Conversas', icon: '<path d="M21 15a2 2 0 0 1-2 2H7l-4 4V5a2 2 0 0 1 2-2h14a2 2 0 0 1 2 2z" />' },
  { id: 'groups', label: 'Grupos', icon: '<path d="M12 2L2 7l10 5 10-5-10-5zM2 17l10 5 10-5M2 12l10 5 10-5" />' },
  { id: 'notifications', label: 'Notificações', icon: '<path d="M18 8A6 6 0 0 0 6 8c0 7-3 9-3 9h18s-3-2-3-9" /><path d="M13.73 21a2 2 0 0 1-3.46 0" />' },
  { id: 'friends', label: 'Amigos', icon: '<path d="M17 21v-2a4 4 0 0 0-4-4H5a4 4 0 0 0-4 4v2" /><circle cx="9" cy="7" r="4" /><path d="M23 21v-2a4 4 0 0 0-3-3.87" /><path d="M16 3.13a4 4 0 0 1 0 7.75" />' },
  { id: 'settings', label: 'Configurações', icon: '<circle cx="12" cy="12" r="3" /><path d="M19.4 15a1.65 1.65 0 0 0 .33 1.82l.06.06a2 2 0 0 1 0 2.83 2 2 0 0 1-2.83 0l-.06-.06a1.65 1.65 0 0 0-1-1.51V3a1 1 0 0 0 0-2h-3a1 1 0 0 0 0 2v5.47a1.65 1.65 0 0 0-1.82.33l-.06.06a2 2 0 0 1 0 2.83 2 2 0 0 1-2.83 0l-.06-.06a1.65 1.65 0 0 0 .33-1.82l.06-.06a2 2 0 0 1 0-2.83 2 2 0 0 1 2.83 0l.06.06a1.65 1.65 0 0 0 1-1.51H21a1 1 0 0 0 0-2h-3a1 1 0 0 0 0-2v-5.47z" />' },
];

export class GlobalRail {
  constructor({ onSectionChange, currentUser }) {
    this.onSectionChange = onSectionChange;
    this.currentUser = currentUser;
    this.element = null;
    this.expanded = false;
    this.activeSection = 'home';
  }

  render() {
    const rail = createElement('nav', {
      id: 'globalRail',
      className: 'global-rail',
    });

    // Top: logo/marca
    const brand = createElement('div', {
      className: 'p-3 flex items-center gap-2 border-b border-bip-border',
    }, [
      createElement('div', {
        className: 'flex h-10 w-10 items-center justify-center rounded-2xl bg-bip-elevated border border-bip-border',
      }, [
        createIcon('<path d="M21 11.5a8.38 8.38 0 0 1-.9 3.8 8.5 8.5 0 0 1-7.6 4.7 8.38 8.38 0 0 1-3.8-.9L3 21l1.9-5.7a8.38 8.38 0 0 1-.9-3.8 8.5 8.5 0 0 1 4.7-7.6 8.38 8.38 0 0 1 3.8-.9h.5a8.48 8.48 0 0 1 8 8v.5z" /><circle cx="9.5" cy="11.5" r="1" /><circle cx="14.5" cy="11.5" r="1" />', 'w-6 h-6'),
      ]),
      this.expanded ? createElement('span', {
        className: 'font-display text-xl font-black tracking-tight text-bip-sand',
      }, [document.createTextNode('Bip Chat')]) : null,
    ]);
    rail.appendChild(brand);

    // Nav items
    const nav = createElement('div', {
      className: 'flex-1 overflow-y-auto p-2',
    });
    NAV_ITEMS.forEach((item) => {
      const btn = createElement('div', {
        className: `nav-item ${this.activeSection === item.id ? 'nav-item-active' : ''}`,
        onclick: () => {
          this.setActive(item.id);
          if (this.onSectionChange) this.onSectionChange(item.id);
        },
      }, [
        createIcon(item.icon, 'w-5 h-5'),
        this.expanded ? createElement('span', {}, [document.createTextNode(item.label)]) : null,
      ]);
      nav.appendChild(btn);
    });
    rail.appendChild(nav);

    // Bottom: user profile toggle
    const userSection = createElement('div', {
      className: 'p-3 border-t border-bip-border',
    }, [
      createButton({
        label: this.expanded ? 'Perfil' : undefined,
        variant: 'ghost',
        icon: createIcon('<path d="M12 20h9" /><path d="M16.5 3.5a2.12 2.12 0 0 1 3 3L7 19l-4 1 1-4Z" />', 'w-5 h-5'),
        onClick: () => {
          if (this.onSectionChange) this.onSectionChange('settings');
        },
      }),
    ]);
    rail.appendChild(userSection);

    // Toggle expand
    const toggle = createButton({
      label: this.expanded ? 'Recolher' : 'Expandir',
      variant: 'ghost',
      icon: createIcon('<polyline points="18 15 12 9 6 15" />', 'w-4 h-4'),
      onClick: () => {
        this.toggleExpand();
      },
    });
    toggle.classList.add('mt-2');
    rail.appendChild(toggle);

    this.element = rail;
    return rail;
  }

  setActive(sectionId) {
    this.activeSection = sectionId;
    this.render();
  }

  toggleExpand() {
    this.expanded = !this.expanded;
    if (this.element) {
      this.element.className = this.expanded ? 'global-rail global-rail-expanded' : 'global-rail';
    }
    this.render();
  }

  updateCurrentUser(user) {
    this.currentUser = user;
  }
}
