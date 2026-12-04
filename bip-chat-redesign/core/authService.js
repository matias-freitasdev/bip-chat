// Bip Chat — Core: Serviço de autenticação
// Gerencia login, cadastro, refresh token e restauração de sessão.
// Utiliza exclusivamente os contratos confirmados do backend:
//   POST /users/login   (form-data)
//   POST /users/register (JSON)
//   POST /users/refresh  (header Bearer refresh_token)
//   GET  /users/me-profile (header Bearer access_token)
// Tokens armazenados em localStorage (mesmo mecanismo do leia/html).

import { authApi, userApi } from '../api/integrationAdapters.js';

const STORAGE_KEY = 'bip_chat_auth';
const ACCESS_TOKEN_KEY = 'bip_chat_access_token';
const REFRESH_TOKEN_KEY = 'bip_chat_refresh_token';
const USER_KEY = 'bip_chat_user';

export class AuthService {
  constructor() {
    this.accessToken = null;
    this.refreshToken = null;
    this.user = null;
    this.isAuthenticated = false;
    this.loading = false;
    this.error = null;
    this.listeners = new Set();

    console.log('[TRACE] AuthService constructor iniciado');
    this._restoreFromStorage();
    console.log('[TRACE] AuthService constructor concluído:', { isAuthenticated: this.isAuthenticated, accessToken: this.accessToken, refreshToken: this.refreshToken, user: this.user });
  }

  _restoreFromStorage() {
    console.log('[TRACE] _restoreFromStorage() iniciado');
    try {
      const accessToken = localStorage.getItem(ACCESS_TOKEN_KEY);
      const refreshToken = localStorage.getItem(REFRESH_TOKEN_KEY);
      const userRaw = localStorage.getItem(USER_KEY);
      console.log('[TRACE]   localStorage accessToken:', accessToken ? 'presente' : 'ausente');
      console.log('[TRACE]   localStorage refreshToken:', refreshToken ? 'presente' : 'ausente');
      console.log('[TRACE]   localStorage userRaw:', userRaw ? 'presente' : 'ausente');
      if (accessToken) this.accessToken = accessToken;
      if (refreshToken) this.refreshToken = refreshToken;
      if (userRaw) this.user = JSON.parse(userRaw);
      this.isAuthenticated = Boolean(this.accessToken && this.refreshToken && this.user);
      console.log('[TRACE] _restoreFromStorage() concluído:', { isAuthenticated: this.isAuthenticated });
    } catch (_) {
      this.accessToken = null;
      this.refreshToken = null;
      this.user = null;
      this.isAuthenticated = false;
      console.log('[TRACE] _restoreFromStorage() catch, isAuthenticated=false');
    }
  }

  _persist() {
    try {
      if (this.accessToken) localStorage.setItem(ACCESS_TOKEN_KEY, this.accessToken);
      else localStorage.removeItem(ACCESS_TOKEN_KEY);
      if (this.refreshToken) localStorage.setItem(REFRESH_TOKEN_KEY, this.refreshToken);
      else localStorage.removeItem(REFRESH_TOKEN_KEY);
      if (this.user) localStorage.setItem(USER_KEY, JSON.stringify(this.user));
      else localStorage.removeItem(USER_KEY);
    } catch (_) {}
  }

  _notify() {
    console.log('[TRACE] _notify() chamado, listeners:', this.listeners.size, 'isAuthenticated:', this.isAuthenticated);
    this.listeners.forEach((fn) => {
      try { fn(this.getState()); } catch (_) {}
    });
  }

  subscribe(fn) {
    console.log('[TRACE] subscribe() chamado, adicionando listener');
    this.listeners.add(fn);
    return () => {
      this.listeners.delete(fn);
    };
  }

  getState() {
    return {
      isAuthenticated: this.isAuthenticated,
      user: this.user,
      accessToken: this.accessToken,
      refreshToken: this.refreshToken,
      loading: this.loading,
      error: this.error,
    };
  }

  setLoading(loading) {
    this.loading = loading;
    this._notify();
  }

  setError(error) {
    this.error = error;
    this._notify();
  }

  clearError() {
    this.error = null;
    this._notify();
  }

  async login(email, password) {
    this.setLoading(true);
    this.clearError();
    try {
      const formData = new FormData();
      formData.append('username', email);
      formData.append('password', password);

      const tokenResponse = await authApi.login(formData);

      this.accessToken = tokenResponse.access_token;
      this.refreshToken = tokenResponse.refresh_token;
      this.isAuthenticated = true;

      // Buscar perfil do usuário logado
      const user = await this.fetchProfile();
      this.user = user;

      this._persist();
      this.setLoading(false);
      this._notify();

      return { success: true, user, tokens: tokenResponse };
    } catch (err) {
      this.setLoading(false);
      this.isAuthenticated = false;
      this.accessToken = null;
      this.refreshToken = null;
      this.user = null;
      this._persist();
      this.setError(err.message || 'Erro ao fazer login');
      this._notify();
      return { success: false, error: err.message || 'Erro ao fazer login', status: err.status };
    }
  }

  async register(username, email, password) {
    this.setLoading(true);
    this.clearError();
    try {
      const user = await authApi.register({ username, email, password });

      this.setLoading(false);
      this._notify();

      return { success: true, user };
    } catch (err) {
      this.setLoading(false);
      this.setError(err.message || 'Erro ao cadastrar');
      this._notify();
      return { success: false, error: err.message || 'Erro ao cadastrar', status: err.status };
    }
  }

  async refresh() {
    if (!this.refreshToken) {
      this.setError('Refresh token não disponível');
      return { success: false, error: 'Refresh token não disponível' };
    }

    try {
      const tokenResponse = await authApi.refresh();

      this.accessToken = tokenResponse.access_token;
      this.refreshToken = tokenResponse.refresh_token;
      this._persist();
      this._notify();

      return { success: true, tokens: tokenResponse };
    } catch (err) {
      this.logout();
      return { success: false, error: err.message || 'Sessão expirada', status: err.status };
    }
  }

  async fetchProfile() {
    if (!this.accessToken) {
      throw new Error('Access token não disponível');
    }
    const user = await userApi.me();
    return user;
  }

  async restoreSession() {
    console.log('[TRACE] restoreSession() iniciado:', { accessToken: !!this.accessToken, refreshToken: !!this.refreshToken, isAuthenticated: this.isAuthenticated });
    if (!this.accessToken || !this.refreshToken) {
      console.log('[TRACE] restoreSession() sem tokens, retornando false');
      return { success: false, error: 'Nenhuma sessão armazenada' };
    }

    this.setLoading(true);
    this.clearError();

    try {
      // Tentar obter perfil com o access token atual
      let user;
      try {
        user = await this.fetchProfile();
        this.user = user;
        this.isAuthenticated = true;
        this._persist();
        this.setLoading(false);
        this._notify();
        return { success: true, user };
      } catch (err) {
        // Access token expirado ou inválido — tentar refresh
        if (err.status === 401) {
          const refreshed = await this.refresh();
          if (!refreshed.success) {
            this.logout();
            this.setLoading(false);
            return { success: false, error: 'Sessão expirada' };
          }
          // Após refresh, tentar perfil novamente
          try {
            user = await this.fetchProfile();
            this.user = user;
            this.isAuthenticated = true;
            this._persist();
            this.setLoading(false);
            this._notify();
            return { success: true, user };
          } catch (profileErr) {
            this.logout();
            this.setLoading(false);
            return { success: false, error: 'Sessão expirada' };
          }
        }
        this.logout();
        this.setLoading(false);
        return { success: false, error: err.message || 'Erro ao restaurar sessão' };
      }
    } catch (err) {
      this.logout();
      this.setLoading(false);
      return { success: false, error: err.message || 'Erro ao restaurar sessão' };
    }
  }

  logout() {
    this.accessToken = null;
    this.refreshToken = null;
    this.user = null;
    this.isAuthenticated = false;
    this.error = null;
    this.loading = false;
    this._persist();
    this._notify();
  }

  getAuthHeaders() {
    const headers = {};
    if (this.accessToken) {
      headers.Authorization = `Bearer ${this.accessToken}`;
    }
    return headers;
  }

  isTokenValid() {
    return Boolean(this.accessToken && this.isAuthenticated);
  }
}

export const authService = new AuthService();
