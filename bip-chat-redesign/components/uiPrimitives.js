// Bip Chat — Componentes: Primitivos de UI
// Blocos de construção reutilizáveis para a interface.
// Cada função recebe dados e retorna um elemento HTMLElement.

export const createElement = (tag, props = {}, children = []) => {
  const el = document.createElement(tag);
  Object.entries(props).forEach(([key, value]) => {
    if (key === 'className') {
      el.className = value;
    } else if (key === 'innerHTML') {
      el.innerHTML = value;
    } else if (key === 'textContent') {
      el.textContent = value;
    } else if (key.startsWith('on') && typeof value === 'function') {
      const eventName = key.slice(2).toLowerCase();
      el.addEventListener(eventName, value);
    } else {
      el.setAttribute(key, value);
    }
  });
  children.forEach((child) => {
    if (child instanceof HTMLElement) {
      el.appendChild(child);
    } else if (typeof child === 'string') {
      el.appendChild(document.createTextNode(child));
    }
  });
  return el;
};

export const createButton = ({ label, onClick, variant = 'secondary', icon = null, disabled = false }) => {
  const btn = createElement('button', {
    className: `btn-base btn-${variant}`,
    type: 'button',
    disabled,
  }, []);
  if (icon) {
    btn.appendChild(icon);
  }
  if (label) {
    btn.appendChild(document.createTextNode(label));
  }
  if (onClick) {
    btn.addEventListener('click', onClick);
  }
  return btn;
};

export const createIcon = (svgPath, className = 'w-5 h-5') => {
  const svg = document.createElementNS('http://www.w3.org/2000/svg', 'svg');
  svg.setAttribute('viewBox', '0 0 24 24');
  svg.setAttribute('fill', 'none');
  svg.setAttribute('stroke', 'currentColor');
  svg.setAttribute('stroke-width', '2');
  svg.setAttribute('stroke-linecap', 'round');
  svg.setAttribute('stroke-linejoin', 'round');
  svg.setAttribute('class', className);
  svg.innerHTML = svgPath;
  return svg;
};

export const createAvatar = ({ label = '?', size = 40, color = '#C29E73' }) => {
  const el = createElement('div', {
    className: 'avatar',
    style: `width: ${size}px; height: ${size}px; color: ${color};`,
  }, [document.createTextNode(label.charAt(0).toUpperCase())]);
  return el;
};

export const createBadge = ({ text, variant = 'member' }) => {
  const el = createElement('span', {
    className: `badge badge-${variant}`,
  }, [document.createTextNode(text)]);
  return el;
};

export const createSeparator = () => {
  return createElement('div', { className: 'separator' });
};

export const createListItem = ({ label, onClick, active = false, icon = null, leadingAvatar = null }) => {
  const children = [];
  if (leadingAvatar) children.push(leadingAvatar);
  if (icon) children.push(icon);
  children.push(createElement('span', {}, [document.createTextNode(label)]));
  const el = createElement('div', {
    className: `list-item ${active ? 'list-item-active' : ''}`,
    onclick: onClick,
  }, children);
  return el;
};

export const createEmptyState = ({ title, message, iconSvg = null }) => {
  const children = [];
  if (iconSvg) children.push(createIcon(iconSvg, 'w-12 h-12'));
  children.push(createElement('h3', { className: 'text-bip-sand font-bold text-lg mb-2' }, [document.createTextNode(title)]));
  children.push(createElement('p', { className: 'text-bip-muted text-sm' }, [document.createTextNode(message)]));
  return createElement('div', { className: 'empty-state' }, children);
};

export const createToast = ({ message, type = 'info', duration = 4000 }) => {
  const toast = createElement('div', {
    className: `toast toast-${type}`,
  }, [
    createElement('span', {}, [document.createTextNode(message)]),
  ]);
  const container = document.getElementById('toast-container') || createToastContainer();
  container.appendChild(toast);
  setTimeout(() => {
    toast.style.opacity = '0';
    toast.style.transform = 'translateY(20px)';
    setTimeout(() => toast.remove(), 300);
  }, duration);
  return toast;
};

const createToastContainer = () => {
  const container = createElement('div', { id: 'toast-container', className: 'toast-container' });
  document.body.appendChild(container);
  return container;
};

export const createLoader = () => {
  return createElement('div', { className: 'loading-container' }, [
    createElement('div', { className: 'spinner' }),
    createElement('p', { className: 'mt-3 text-bip-muted text-sm' }, [document.createTextNode('Carregando...')]),
  ]);
};

export const escapeHtml = (text) => {
  if (!text) return '';
  const div = document.createElement('div');
  div.textContent = String(text);
  return div.innerHTML;
};
