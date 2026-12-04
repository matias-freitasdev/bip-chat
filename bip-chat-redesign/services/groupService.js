// Bip Chat — Serviço: Grupos (REST)
// Contratos:
//   GET    /groups/                              listar grupos
//   POST   /groups/                              criar grupo
//   GET    /groups/:id                           detalhes (membros)
//   PATCH  /groups/:id                           atualizar (owner/admin)
//   DELETE /groups/:id                           excluir (owner)
//   GET    /groups/:id/members                   listar membros
//   POST   /groups/:id/members                   adicionar membro (owner/admin)
//   DELETE /groups/:id/members/:userId           remover membro (owner/admin)
//   PATCH  /groups/:id/members/:userId/role      alterar papel (owner)
//   POST   /groups/:id/leave                     sair do grupo

import { apiClient } from '../core/apiClient.js';
import { isOwner, isAdminOrOwner, isMember, canManageChannels, canEditGroup, canManageMembers, getUserRole } from '../core/permissions.js';

export class GroupService {
  constructor() {
    this.groups = [];
    this.activeGroupId = null;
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
      groups: this.groups,
      activeGroupId: this.activeGroupId,
    };
  }

  async listGroups() {
    const data = await apiClient.get('/groups/');
    this.groups = Array.isArray(data) ? data : [];
    this._notify();
    return this.groups;
  }

  async getGroup(groupId) {
    return apiClient.get(`/groups/${groupId}`);
  }

  async createGroup({ name, description = '', imageUrl = null }) {
    const body = { name };
    if (description) body.description = description;
    if (imageUrl) body.image_url = imageUrl;
    const data = await apiClient.post('/groups/', body);
    this.groups.unshift(data);
    this._notify();
    return data;
  }

  async updateGroup(groupId, data) {
    return apiClient.patch(`/groups/${groupId}`, data);
  }

  async deleteGroup(groupId) {
    await apiClient.delete(`/groups/${groupId}`);
    this.groups = this.groups.filter((g) => g.id !== groupId);
    if (this.activeGroupId === groupId) {
      this.activeGroupId = null;
    }
    this._notify();
  }

  async listMembers(groupId) {
    return apiClient.get(`/groups/${groupId}/members`);
  }

  async addMember(groupId, userId) {
    return apiClient.post(`/groups/${groupId}/members`, { user_id: userId });
  }

  async removeMember(groupId, userId) {
    await apiClient.delete(`/groups/${groupId}/members/${userId}`);
  }

  async changeRole(groupId, userId, role) {
    return apiClient.patch(`/groups/${groupId}/members/${userId}/role`, { role });
  }

  async leaveGroup(groupId) {
    await apiClient.post(`/groups/${groupId}/leave`, null);
    this.groups = this.groups.filter((g) => g.id !== groupId);
    if (this.activeGroupId === groupId) {
      this.activeGroupId = null;
    }
    this._notify();
  }

  // Helpers de permissão (usam GroupMember.role — fonte de verdade)
  userRole(group, userId) {
    return getUserRole(group, userId);
  }

  isOwner(group, userId) {
    return isOwner(group, userId);
  }

  isAdminOrOwner(group, userId) {
    return isAdminOrOwner(group, userId);
  }

  isMemberOf(group, userId) {
    return isMember(group, userId);
  }

  canManageChannelsOf(group, userId) {
    return canManageChannels(group, userId);
  }

  canEditGroupOf(group, userId) {
    return canEditGroup(group, userId);
  }

  canManageMembersOf(group, userId) {
    return canManageMembers(group, userId);
  }

  setActiveGroup(groupId) {
    this.activeGroupId = groupId;
    this._notify();
  }
}

export const groupService = new GroupService();
