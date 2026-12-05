// Bip Chat — Core: Cliente REST
// Requisições autenticadas ao backend usando os contratos confirmados.
// Utiliza o access_token do AuthService no header Authorization: Bearer.

import { authService } from './authService.js';

const API_BASE_URL = window.location.hostname === 'localhost' || window.location.hostname === '127.0.0.1'
  ? ''
  : 'https://bip-chat.onrender.com';

export class ApiClient {
  constructor() {
    this.baseURL = API_BASE_URL;
  }

  _headers(extra = {}) {
    const headers = {};
    const token = authService.accessToken;
    if (token) {
      headers.Authorization = `Bearer ${token}`;
    }
    Object.entries(extra).forEach(([key, value]) => {
      headers[key] = value;
    });
    return headers;
  }

  async request(path, options = {}) {
    const headers = this._headers(options.headers || {});
    const response = await fetch(`${this.baseURL}${path}`, {
      ...options,
      headers,
    });

    if (response.status === 401) {
      const err = new Error('Sessão expirada');
      err.status = 401;
      err.code = 'SESSION_EXPIRED';
      throw err;
    }

    if (response.status === 204) return null;
    if (response.status === 409 || response.status === 403 || response.status === 404 || response.status === 400 || response.status === 422) {
      let body = null;
      try { body = await response.json(); } catch (_) {}
      const err = new Error(body && body.detail ? body.detail : `Erro ${response.status}`);
      err.status = response.status;
      err.body = body;
      throw err;
    }

    if (!response.ok) {
      const err = new Error(`Erro ${response.status}`);
      err.status = response.status;
      throw err;
    }

    return response.json();
  }

  get(path, options = {}) {
    return this.request(path, { method: 'GET', ...options });
  }

  post(path, body, options = {}) {
    const isFormData = body instanceof FormData;
    return this.request(path, {
      method: 'POST',
      headers: isFormData ? {} : { 'Content-Type': 'application/json' },
      body: isFormData ? body : JSON.stringify(body),
      ...options,
    });
  }

  patch(path, body, options = {}) {
    return this.request(path, {
      method: 'PATCH',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(body),
      ...options,
    });
  }

  delete(path, options = {}) {
    return this.request(path, { method: 'DELETE', ...options });
  }
}

export const apiClient = new ApiClient();
