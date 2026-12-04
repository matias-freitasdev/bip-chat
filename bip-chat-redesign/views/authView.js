// Bip Chat — View: Tela de autenticação (login e cadastro)
// Renderiza formulários de login e cadastro com validação, feedback e loading.
// Integra-se ao AuthService para autenticação real com o backend.

import { createElement, createIcon, createButton, createToast } from '../components/uiPrimitives.js';
import { authService } from '../core/authService.js';
import { soundManager } from '../core/soundManager.js';

const VALIDATION = {
  required: (value) => (value && String(value).trim() !== '') || 'Este campo é obrigatório.',
  email: (value) => {
    const re = /^[^\s@]+@[^\s@]+\.[^\s@]+$/;
    return re.test(String(value)) || 'E-mail inválido.';
  },
  minLength: (min) => (value) =>
    String(value).length >= min || `Mínimo de ${min} caracteres.`,
  match: (otherValue, label) => (value) =>
    value === otherValue || `${label} não confere.`,
};

export class AuthView {
  constructor({ onAuthenticated }) {
    this.onAuthenticated = onAuthenticated;
    this.element = null;
    this.mode = 'login'; // 'login' | 'register'
    this.loading = false;
    this.error = null;

    // Inscrever no authService para reagir a mudanças
    this.unsubscribe = authService.subscribe((state) => {
      this.loading = state.loading;
      this.error = state.error;
      if (state.isAuthenticated && state.user) {
        if (this.onAuthenticated) this.onAuthenticated(state.user);
      }
      this.render();
    });
  }

  render() {
    const container = createElement('div', {
      className: 'auth-view h-full flex items-center justify-center bg-bip-void p-4',
    });

    const card = createElement('div', {
      className: 'auth-card w-full max-w-md bg-bip-card border border-bip-border rounded-2xl p-6 shadow-panel',
    });

    // Header com logo e título
    const header = createElement('div', { className: 'auth-header text-center mb-6' }, [
      createElement('div', {
        className: 'flex h-12 w-12 items-center justify-center rounded-2xl bg-bip-elevated border border-bip-border mx-auto mb-3',
      }, [
        createIcon('<path d="M21 11.5a8.38 8.38 0 0 1-.9 3.8 8.5 8.5 0 0 1-7.6 4.7 8.38 8.38 0 0 1-3.8-.9L3 21l1.9-5.7a8.38 8.38 0 0 1-.9-3.8 8.5 8.5 0 0 1 4.7-7.6 8.38 8.38 0 0 1 3.8-.9h.5a8.48 8.48 0 0 1 8 8v.5z" />', 'w-6 h-6 text-bip-clay'),
      ]),
      createElement('h1', {
        className: 'font-display text-2xl font-black tracking-tight text-bip-sand',
      }, [document.createTextNode(this.mode === 'login' ? 'Entrar' : 'Criar conta')]),
      createElement('p', {
        className: 'text-bip-muted text-sm mt-1',
      }, [
        document.createTextNode(
          this.mode === 'login'
            ? 'Bem-vindo de volta ao Bip Chat'
            : 'Junte-se ao Bip Chat — conversas privadas, grupos e canais.'
        ),
      ]),
    ]);
    card.appendChild(header);

    // Mensagem de erro
    if (this.error) {
      card.appendChild(this.renderError());
    }

    // Formulário
    const form = createElement('form', {
      className: 'auth-form space-y-4',
      onsubmit: (e) => {
        e.preventDefault();
        this.handleSubmit();
      },
    }, [this.renderFormFields()]);
    card.appendChild(form);

    // Botão alternar modo
    const toggle = createElement('div', {
      className: 'auth-toggle mt-6 text-center',
    }, [
      createElement('span', {
        className: 'text-bip-muted text-sm',
      }, [document.createTextNode(this.mode === 'login' ? 'Não tem conta? ' : 'Já tem conta? ')]),
      createElement('button', {
        className: 'text-bip-clay font-bold text-sm hover:underline',
        onclick: () => {
          this.toggleMode();
          soundManager.play('button-click');
        },
      }, [document.createTextNode(this.mode === 'login' ? 'Cadastre-se' : 'Entrar')]),
    ]);
    card.appendChild(toggle);

    container.appendChild(card);
    this.element = container;
    return container;
  }

  renderError() {
    return createElement('div', {
      className: 'auth-error mb-4 p-3 rounded-lg bg-bip-border/20 border border-bip-border/50 text-bip-amber text-sm',
    }, [document.createTextNode(this.error)]);
  }

  renderFormFields() {
    const fields = [];

    if (this.mode === 'register') {
      // Nome
      fields.push(this.renderInput({
        name: 'name',
        label: 'Nome completo',
        type: 'text',
        placeholder: 'Seu nome',
        icon: '<path d="M16 21v-2a4 4 0 0 0-4-4H5a4 4 0 0 0-4 4v2" /><circle cx="8.5" cy="7" r="4" />',
      }));
    }

    // E-mail
    fields.push(this.renderInput({
      name: 'email',
      label: 'E-mail',
      type: 'email',
      placeholder: 'seu@email.com',
      icon: '<path d="M4 4h16c1.1 0 2 .9 2 2v12c0 1.1-.9 2-2 2H4c-1.1 0-2-.9-2-2V6c0-1.1.9-2 2-2z" /><polyline points="22,6 12,13 2,6" />',
    }));

    // Senha
    fields.push(this.renderInput({
      name: 'password',
      label: 'Senha',
      type: 'password',
      placeholder: '••••••••',
      icon: '<rect x="3" y="11" width="18" height="11" rx="2" ry="2" /><path d="M7 11V7a5 5 0 0 1 10 0v4" />',
    }));

    if (this.mode === 'register') {
      // Confirma senha
      fields.push(this.renderInput({
        name: 'confirmPassword',
        label: 'Confirmar senha',
        type: 'password',
        placeholder: '••••••••',
        icon: '<rect x="3" y="11" width="18" height="11" rx="2" ry="2" /><path d="M7 11V7a5 5 0 0 1 10 0v4" />',
      }));
    }

    // Botão submit
    const submitBtn = createButton({
      label: this.loading ? 'Carregando...' : (this.mode === 'login' ? 'Entrar' : 'Criar conta'),
      variant: 'primary',
      disabled: this.loading,
    });
    submitBtn.className = 'auth-submit w-full';

    fields.push(submitBtn);

    return fields;
  }

  renderInput({ name, label, type, placeholder, icon }) {
    const container = createElement('div', { className: 'auth-field' });

    const iconEl = createElement('div', {
      className: 'auth-field-icon',
    }, [createIcon(icon, 'w-5 h-5 text-bip-muted')]);

    const input = createElement('input', {
      className: 'auth-field-input w-full pl-10',
      type,
      placeholder,
      name,
      required: true,
    });

    container.appendChild(iconEl);
    container.appendChild(input);
    return container;
  }

  toggleMode() {
    this.mode = this.mode === 'login' ? 'register' : 'login';
    this.error = null;
    this.render();
    this.mount();
  }

  mount() {
    const appEl = document.getElementById('app');
    if (!appEl) return;
    appEl.innerHTML = '';
    appEl.appendChild(this.render());
  }

  async handleSubmit() {
    this.error = null;

    const formData = new FormData(this.element.querySelector('form'));
    const name = formData.get('name');
    const email = formData.get('email');
    const password = formData.get('password');
    const confirmPassword = formData.get('confirmPassword');

    // Validação
    if (this.mode === 'register') {
      if (!VALIDATION.required(name)) {
        this.showFieldError('name', VALIDATION.required(name) === true ? '' : VALIDATION.required(name));
        return;
      }
    }
    if (!VALIDATION.required(email)) {
      this.showFieldError('email', VALIDATION.required(email) === true ? '' : VALIDATION.required(email));
      return;
    }
    if (!VALIDATION.email(email)) {
      this.showFieldError('email', VALIDATION.email(email));
      return;
    }
    if (!VALIDATION.required(password)) {
      this.showFieldError('password', VALIDATION.required(password) === true ? '' : VALIDATION.required(password));
      return;
    }
    if (this.mode === 'register') {
      if (!VALIDATION.minLength(6)(password)) {
        this.showFieldError('password', VALIDATION.minLength(6)(password));
        return;
      }
      if (!VALIDATION.match(password, 'Senha')(confirmPassword)) {
        this.showFieldError('confirmPassword', VALIDATION.match(password, 'Senha')(confirmPassword));
        return;
      }
    }

    if (this.mode === 'login') {
      const result = await authService.login(email, password);
      if (!result.success) {
        createToast({ message: result.error, type: 'error' });
        soundManager.play('button-click');
      }
    } else {
      const result = await authService.register(name, email, password);
      if (!result.success) {
        createToast({ message: result.error, type: 'error' });
        soundManager.play('button-click');
      } else {
        createToast({ message: 'Conta criada com sucesso! Faça login.', type: 'success' });
        this.toggleMode();
      }
    }
  }

  showFieldError(fieldName, message) {
    const input = this.element.querySelector(`input[name="${fieldName}"]`);
    if (!input) return;
    input.classList.add('auth-field-error');
    // Remover erro ao digitar
    input.addEventListener('input', () => {
      input.classList.remove('auth-field-error');
    }, { once: true });
  }

  destroy() {
    if (this.unsubscribe) this.unsubscribe();
  }
}
