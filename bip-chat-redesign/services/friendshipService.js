// Bip Chat — Serviço: Amizades (REST)
// Contratos:
//   POST   /friendships/request              enviar solicitação (body: {addressee_id})
//   GET    /friendships/requests/received    listar recebidas pendentes
//   GET    /friendships/requests/sent        listar enviadas pendentes
//   POST   /friendships/{id}/accept          aceitar solicitação
//   POST   /friendships/{id}/decline         rejeitar solicitação
//   DELETE /friendships/{id}/cancel          cancelar solicitação enviada
//   GET    /friendships/                     listar amigos (aceitas)
//   DELETE /friendships/{id}/remove          remover amizade
//   GET    /friendships/status/{user_id}     status entre dois usuários

import { apiClient } from '../core/apiClient.js';

export class FriendshipService {
  constructor() {
    this.friends = [];
    this.requestsReceived = [];
    this.requestsSent = [];
    this.statusCache = {}; // userId -> FriendshipStatus
    this.listeners = new Set();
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
      friends: this.friends,
      requestsReceived: this.requestsReceived,
      requestsSent: this.requestsSent,
      statusCache: this.statusCache,
    };
  }

  async searchUsers(query) {
    return apiClient.get(`/users/search?q=${encodeURIComponent(query)}`);
  }

  async getStatus(otherUserId) {
    const status = await apiClient.get(`/friendships/status/${otherUserId}`);
    this.statusCache[otherUserId] = status;
    this._notify();
    return status;
  }

  async listFriends() {
    const data = await apiClient.get('/friendships/');
    this.friends = Array.isArray(data) ? data : [];
    this._notify();
    return this.friends;
  }

  async listRequestsReceived() {
    const data = await apiClient.get('/friendships/requests/received');
    this.requestsReceived = Array.isArray(data) ? data : [];
    this._notify();
    return this.requestsReceived;
  }

  async listRequestsSent() {
    const data = await apiClient.get('/friendships/requests/sent');
    this.requestsSent = Array.isArray(data) ? data : [];
    this._notify();
    return this.requestsSent;
  }

  async sendRequest(addresseeId) {
    const data = await apiClient.post('/friendships/request', { addressee_id: addresseeId });
    // Adicionar à lista de enviadas se for nova
    if (data.status === 'pending') {
      this.requestsSent = [...this.requestsSent, data];
    }
    // Atualizar cache de status
    this.statusCache[addresseeId] = {
      user_id: addresseeId,
      status: 'pending_sent',
      friendship_id: data.id,
      requester_id: data.requester_id,
      addressee_id: data.addressee_id,
    };
    this._notify();
    return data;
  }

  async acceptRequest(friendshipId) {
    const data = await apiClient.post(`/friendships/${friendshipId}/accept`);
    // Remover da lista de recebidas
    this.requestsReceived = this.requestsReceived.filter((r) => r.id !== friendshipId);
    // Adicionar aos amigos
    this.friends = [...this.friends, data];
    this._notify();
    return data;
  }

  async declineRequest(friendshipId) {
    await apiClient.post(`/friendships/${friendshipId}/decline`);
    this.requestsReceived = this.requestsReceived.filter((r) => r.id !== friendshipId);
    this._notify();
  }

  async cancelRequest(friendshipId) {
    await apiClient.delete(`/friendships/${friendshipId}/cancel`);
    this.requestsSent = this.requestsSent.filter((r) => r.id !== friendshipId);
    this._notify();
  }

  async removeFriendship(friendshipId) {
    await apiClient.delete(`/friendships/${friendshipId}/remove`);
    // Remover de todas as listas
    this.friends = this.friends.filter((f) => f.id !== friendshipId);
    this.requestsReceived = this.requestsReceived.filter((r) => r.id !== friendshipId);
    this.requestsSent = this.requestsSent.filter((r) => r.id !== friendshipId);
    // Limpar cache de status para usuários envolvidos
    this._notify();
  }

  clearStatusCache(userId) {
    if (userId) {
      delete this.statusCache[userId];
    } else {
      this.statusCache = {};
    }
    this._notify();
  }
}

export const friendshipService = new FriendshipService();
