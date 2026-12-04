// Bip Chat — Serviço: Conversas e Mensagens (REST + WebSocket)
// Contratos:
//   GET    /conversations/              listar conversas
//   POST   /conversations/              criar/recuperar DM
//   GET    /conversations/existing/:id  buscar DM existente
//   GET    /conversations/:id           detalhes
//   POST   /conversations/:id/messages  enviar mensagem
//   GET    /conversations/:id/messages  listar histórico
//   WS     /ws/conversations/:id        mensagens em tempo real

import { apiClient } from '../core/apiClient.js';
import { wsClient } from '../core/wsClient.js';
import { authService } from '../core/authService.js';

export class ConversationService {
  constructor() {
    this.conversations = [];
    this.messages = new Map(); // conversationId -> Message[]
    this.activeConversationId = null;
    this.listeners = new Set();
    this.wsConnected = false;
  }

  _notify() {
    this.listeners.forEach((fn) => {
      try { fn(this.getState()); } catch (_) {}
    });
  }

  subscribe(fn) {
    this.listeners.add(fn);
    return () => { this.listeners.delete(fn); };
  }

  getState() {
    return {
      conversations: this.conversations,
      activeConversationId: this.activeConversationId,
      messages: this.activeConversationId ? (this.messages.get(this.activeConversationId) || []) : [],
      wsConnected: this.wsConnected,
    };
  }

  async listConversations() {
    const data = await apiClient.get('/conversations/');
    this.conversations = Array.isArray(data) ? data : [];
    this._notify();
    return this.conversations;
  }

  async getConversation(conversationId) {
    return apiClient.get(`/conversations/${conversationId}`);
  }

  async findExistingConversation(otherUserId) {
    return apiClient.get(`/conversations/existing/${otherUserId}`);
  }

  async createDirectMessage(recipientId) {
    const data = await apiClient.post('/conversations/', { recipient_id: recipientId });
    this.conversations.unshift(data);
    this._notify();
    return data;
  }

  async createDirectMessageByUsername(recipientUsername) {
    const data = await apiClient.post('/conversations/', { recipient_username: recipientUsername });
    this.conversations.unshift(data);
    this._notify();
    return data;
  }

  async loadMessages(conversationId, limit = 50, offset = 0) {
    const data = await apiClient.get(`/conversations/${conversationId}/messages?limit=${limit}&offset=${offset}`);
    const msgs = Array.isArray(data) ? data : [];
    this.messages.set(conversationId, msgs);
    this._notify();
    return msgs;
  }

  async sendMessage(conversationId, content) {
    // Tentar via WebSocket primeiro, depois REST como fallback
    if (wsClient.isConnected(conversationId)) {
      const result = wsClient.send(conversationId, content);
      if (result.success) {
        return { success: true, via: 'websocket' };
      }
    }

    const data = await apiClient.post(`/conversations/${conversationId}/messages`, { content });
    this._appendMessage(conversationId, data);
    return { success: true, via: 'rest', message: data };
  }

  _appendMessage(conversationId, message) {
    const existing = this.messages.get(conversationId) || [];
    const alreadyExists = existing.some((m) => m.id === message.id);
    if (!alreadyExists) {
      this.messages.set(conversationId, [...existing, message]);
    }
    this._notify();
  }

  addMessage(message) {
    const cid = message.conversation_id;
    if (!cid) return;
    const existing = this.messages.get(cid) || [];
    const alreadyExists = existing.some((m) => m.id === message.id);
    if (!alreadyExists) {
      this.messages.set(cid, [...existing, message]);
      this._notify();
    }
  }

  setActiveConversation(conversationId) {
    this.activeConversationId = conversationId;
    this._notify();
  }

  connectWebSocket(conversationId, onMessage, onError, onStatusChange) {
    wsClient.setToken(authService.accessToken);
    const conn = wsClient.connect(conversationId, (msg) => {
      this.addMessage(msg);
      onMessage?.(msg);
    }, onError, (status) => {
      this.wsConnected = status.status === 'connected';
      this._notify();
      onStatusChange?.(status);
    });
    return conn;
  }

  disconnectWebSocket(conversationId) {
    wsClient.disconnect(conversationId);
    this.wsConnected = false;
    this._notify();
  }

  disconnectAllWebSockets() {
    wsClient.disconnectAll();
    this.wsConnected = false;
    this._notify();
  }

  getWsStatus(conversationId) {
    return wsClient.getStatus(conversationId);
  }
}

export const conversationService = new ConversationService();
