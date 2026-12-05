// Bip Chat — Serviço: Notificações WebSocket
// Contrato: WS /ws/notifications?token=<jwt>
//   Conectar → servidor envia {"type":"unread_count","data":{"count":N}}
//   Enviar   → {"type":"mark_as_read","notification_id":<id>}  ou  {"type":"mark_all_as_read"}
//   Receber  → {"type":"unread_count","data":{"count":N}}  ou  evento de nova notificação

import { authService } from '../core/authService.js';
import { notificationService } from './notificationService.js';
import { soundManager } from '../core/soundManager.js';

const WS_BASE_URL = window.location.hostname === 'localhost' || window.location.hostname === '127.0.0.1'
  ? 'ws://localhost:8000'
  : 'wss://bip-chat.onrender.com';
const RECONNECT_BASE_DELAY = 1000;
const MAX_RECONNECT_DELAY = 30000;
const HEARTBEAT_INTERVAL = 25000;

export class NotificationWsService {
  constructor() {
    this.ws = null;
    this.token = null;
    this.status = 'disconnected'; // connecting | connected | disconnected | reconnecting
    this.reconnectAttempts = 0;
    this.reconnectTimer = null;
    this.heartbeatTimer = null;
    this.shouldReconnect = true;
    this.listeners = new Set(); // (event) => void
  }

  _notify(event) {
    this.listeners.forEach((fn) => {
      try { fn(event); } catch (_) {}
    });
  }

  subscribe(fn) {
    this.listeners.add(fn);
    return () => { this.listeners.delete(fn); };
  }

  setToken(token) {
    this.token = token;
  }

  connect() {
    if (this.ws && (this.ws.readyState === WebSocket.OPEN || this.ws.readyState === WebSocket.CONNECTING)) {
      return;
    }
    if (!this.token) {
      this.status = 'disconnected';
      this._notify({ type: 'status', status: 'disconnected', reason: 'no_token' });
      return;
    }

    this.status = 'connecting';
    this._notify({ type: 'status', status: 'connecting' });

    const url = `${WS_BASE_URL}/ws/notifications?token=${encodeURIComponent(this.token)}`;

    try {
      this.ws = new WebSocket(url);
    } catch (err) {
      this.status = 'disconnected';
      this._notify({ type: 'status', status: 'disconnected', error: err.message });
      this._scheduleReconnect();
      return;
    }

    this.ws.onopen = () => {
      this.status = 'connected';
      this.reconnectAttempts = 0;
      this._notify({ type: 'status', status: 'connected' });
      this._startHeartbeat();
    };

    this.ws.onmessage = (event) => {
      try {
        const data = JSON.parse(event.data);
        if (data.type === 'unread_count') {
          notificationService.unreadCount = data.data && typeof data.data.count === 'number' ? data.data.count : 0;
          notificationService._notify();
          this._notify({ type: 'unread_count', count: notificationService.unreadCount });
          soundManager.play('notification');
        } else if (data.type === 'notification' || data.type === 'new_notification') {
          notificationService.addNotification(data.data);
          soundManager.play('notification');
        } else if (data.type === 'error') {
          this._notify({ type: 'error', error: data.data });
        }
      } catch (_) {}
    };

    this.ws.onclose = (event) => {
      this._stopHeartbeat();
      this.ws = null;

      if (event.code === 1008) {
        this._notify({ type: 'session_expired', message: 'Sessão expirada ou token inválido' });
        if (!this.shouldReconnect) {
          this.status = 'disconnected';
          this._notify({ type: 'status', status: 'disconnected', reason: 'session_expired' });
          return;
        }
      }

      if (this.shouldReconnect) {
        this.status = 'reconnecting';
        this._notify({ type: 'status', status: 'reconnecting' });
        this._scheduleReconnect();
      } else {
        this.status = 'disconnected';
        this._notify({ type: 'status', status: 'disconnected' });
      }
    };

    this.ws.onerror = (err) => {
      this._notify({ type: 'error', error: { code: 'WS_ERROR', message: 'Erro de conexão WebSocket de notificações' } });
    };
  }

  _startHeartbeat() {
    this._stopHeartbeat();
    this.heartbeatTimer = setInterval(() => {
      if (this.ws && this.ws.readyState === WebSocket.OPEN) {
        this.ws.send(JSON.stringify({ type: 'ping' }));
      }
    }, HEARTBEAT_INTERVAL);
  }

  _stopHeartbeat() {
    if (this.heartbeatTimer) {
      clearInterval(this.heartbeatTimer);
      this.heartbeatTimer = null;
    }
  }

  _scheduleReconnect() {
    if (this.reconnectTimer) {
      clearTimeout(this.reconnectTimer);
    }
    this.reconnectAttempts++;
    const delay = Math.min(RECONNECT_BASE_DELAY * Math.pow(2, this.reconnectAttempts - 1), MAX_RECONNECT_DELAY);
    this.reconnectTimer = setTimeout(() => {
      this.connect();
    }, delay);
  }

  send(eventType, payload = {}) {
    if (!this.ws || this.ws.readyState !== WebSocket.OPEN) {
      return { success: false, error: 'WebSocket de notificações não conectado' };
    }
    const message = { type: eventType, ...payload };
    this.ws.send(JSON.stringify(message));
    return { success: true };
  }

  markAsRead(notificationId) {
    return this.send('mark_as_read', { notification_id: notificationId });
  }

  markAllAsRead() {
    return this.send('mark_all_as_read', {});
  }

  close() {
    this.shouldReconnect = false;
    if (this.reconnectTimer) {
      clearTimeout(this.reconnectTimer);
      this.reconnectTimer = null;
    }
    this._stopHeartbeat();
    if (this.ws) {
      this.ws.close();
      this.ws = null;
    }
    this.status = 'disconnected';
    this._notify({ type: 'status', status: 'disconnected' });
  }

  getStatus() {
    return { status: this.status, reconnectAttempts: this.reconnectAttempts };
  }
}

export const notificationWsService = new NotificationWsService();
