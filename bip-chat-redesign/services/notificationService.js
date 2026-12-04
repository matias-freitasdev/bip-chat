// Bip Chat — Serviço: Notificações (REST)
// Contratos confirmados:
//   GET    /notifications                    listar (?unread_only, limit, offset)
//   GET    /notifications/unread-count       contar não lidas {count}
//   PATCH  /notifications/{id}/read          marcar como lida
//   PATCH  /notifications/read-all           marcar todas como lidas {marked_count}
//   DELETE /notifications/{id}               excluir

import { apiClient } from '../core/apiClient.js';

export class NotificationService {
  constructor() {
    this.notifications = [];
    this.unreadCount = 0;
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
      notifications: this.notifications,
      unreadCount: this.unreadCount,
    };
  }

  async list({ unreadOnly = false, limit = 50, offset = 0 } = {}) {
    const qs = new URLSearchParams();
    if (unreadOnly) qs.set('unread_only', 'true');
    qs.set('limit', String(limit));
    qs.set('offset', String(offset));
    const data = await apiClient.get(`/notifications?${qs.toString()}`);
    this.notifications = Array.isArray(data) ? data : [];
    this._notify();
    return this.notifications;
  }

  async getUnreadCount() {
    const data = await apiClient.get('/notifications/unread-count');
    this.unreadCount = data && typeof data.count === 'number' ? data.count : 0;
    this._notify();
    return this.unreadCount;
  }

  async markAsRead(notificationId) {
    const data = await apiClient.patch(`/notifications/${notificationId}/read`);
    if (data && data.id) {
      const idx = this.notifications.findIndex((n) => n.id === data.id);
      if (idx >= 0) {
        this.notifications[idx] = { ...this.notifications[idx], ...data };
      } else {
        this.notifications = [data, ...this.notifications];
      }
      this.unreadCount = Math.max(0, this.unreadCount - (data.read ? 1 : 0));
    }
    this._notify();
    return data;
  }

  async markAllAsRead() {
    const data = await apiClient.patch('/notifications/read-all');
    this.notifications = this.notifications.map((n) => ({ ...n, read: true }));
    this.unreadCount = 0;
    this._notify();
    return data && typeof data.marked_count === 'number' ? data.marked_count : this.notifications.length;
  }

  async deleteNotification(notificationId) {
    await apiClient.delete(`/notifications/${notificationId}`);
    this.notifications = this.notifications.filter((n) => n.id !== notificationId);
    this._notify();
  }

  addNotification(notification) {
    const exists = this.notifications.find((n) => n.id === notification.id);
    if (exists) {
      Object.assign(exists, notification);
    } else {
      this.notifications = [notification, ...this.notifications];
    }
    if (!notification.read) {
      this.unreadCount += 1;
    }
    this._notify();
  }

  removeNotification(notificationId) {
    const notif = this.notifications.find((n) => n.id === notificationId);
    this.notifications = this.notifications.filter((n) => n.id !== notificationId);
    if (notif && !notif.read) {
      this.unreadCount = Math.max(0, this.unreadCount - 1);
    }
    this._notify();
  }

  clear() {
    this.notifications = [];
    this.unreadCount = 0;
    this._notify();
  }
}

export const notificationService = new NotificationService();
