// Bip Chat — Serviço: Convites de Grupo (REST)
// Contratos:
//   POST   /groups/{group_id}/invitations              enviar convite (body: {invitee_id})
//   GET    /groups/invitations/pending                 listar recebidos pendentes
//   POST   /groups/invitations/{id}/respond            responder (body: {accept})
//   DELETE /groups/invitations/{id}                    excluir convite

import { apiClient } from '../core/apiClient.js';

export class GroupInvitationService {
  constructor() {
    this.invitations = [];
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
      invitations: this.invitations,
    };
  }

  async listPending() {
    const data = await apiClient.get('/groups/invitations/pending');
    this.invitations = Array.isArray(data) ? data : [];
    this._notify();
    return this.invitations;
  }

  async createInvitation(groupId, inviteeId) {
    const data = await apiClient.post(`/groups/${groupId}/invitations`, { invitee_id: inviteeId });
    // Se for novo (201), adicionar à lista. Se idempotente (200), também adicionar se não existir
    const existing = this.invitations.find((i) => i.id === data.id);
    if (!existing) {
      this.invitations = [...this.invitations, data];
    }
    this._notify();
    return data;
  }

  async respondInvitation(invitationId, accept) {
    const data = await apiClient.post(`/groups/invitations/${invitationId}/respond`, { accept });
    // Remover da lista de pendentes
    this.invitations = this.invitations.filter((i) => i.id !== invitationId);
    this._notify();
    return data;
  }

  async deleteInvitation(invitationId) {
    await apiClient.delete(`/groups/invitations/${invitationId}`);
    this.invitations = this.invitations.filter((i) => i.id !== invitationId);
    this._notify();
  }
}

export const groupInvitationService = new GroupInvitationService();
