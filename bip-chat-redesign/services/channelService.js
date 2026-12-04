// Bip Chat — Serviço: Canais de Texto (REST)
// Contratos:
//   GET    /groups/:group_id/channels           listar canais (membro)
//   POST   /groups/:group_id/channels           criar canal (OWNER)
//   GET    /channels/:channel_id                detalhes (membro)
//   PATCH  /channels/:channel_id                renomear/atualizar (OWNER)
//   DELETE /channels/:channel_id                excluir (OWNER)
// Restrições:
//   Canal #geral (is_default) não pode ser renomeado nem excluído.
//   Apenas OWNER (via GroupMember.role) pode criar/atualizar/excluir canais.

import { apiClient } from '../core/apiClient.js';
import { isOwner } from '../core/permissions.js';

export class ChannelService {
  constructor() {
    this.channels = new Map(); // groupId -> Channel[]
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
      channels: Object.fromEntries(this.channels),
    };
  }

  async listChannels(groupId) {
    const data = await apiClient.get(`/groups/${groupId}/channels`);
    const channels = Array.isArray(data) ? data : [];
    this.channels.set(groupId, channels);
    this._notify();
    return channels;
  }

  async getChannel(channelId) {
    return apiClient.get(`/channels/${channelId}`);
  }

  async createChannel(groupId, { name, topic = null, isDefault = false }) {
    const group = this._getGroupForChannels(groupId);
    if (group && !isOwner(group, authService.user?.id)) {
      const err = new Error('Apenas o owner pode criar canais');
      err.status = 403;
      throw err;
    }
    const data = await apiClient.post(`/groups/${groupId}/channels`, {
      name,
      topic,
      is_default: isDefault,
    });
    const existing = this.channels.get(groupId) || [];
    this.channels.set(groupId, [...existing, data]);
    this._notify();
    return data;
  }

  async updateChannel(channelId, data) {
    return apiClient.patch(`/channels/${channelId}`, data);
  }

  async deleteChannel(channelId) {
    await apiClient.delete(`/channels/${channelId}`);
    this.channels.forEach((channels, groupId) => {
      this.channels.set(groupId, channels.filter((c) => c.id !== channelId));
    });
    this._notify();
  }

  _getGroupForChannels(groupId) {
    // Retorna o grupo se estiver em cache, para verificação de permissão
    return null;
  }

  getDefaultChannel(channels) {
    return channels.find((c) => c.is_default === true);
  }

  isDefaultChannel(channel) {
    return channel && channel.is_default === true;
  }
}

import { authService } from '../core/authService.js';

export const channelService = new ChannelService();
