// Bip Chat — Core: Cliente WebSocket
// Gerencia conexões WS por conversa com reconexão automática,
// prevenção de conexões duplicadas, tratamento de sessão expirada
// e indicador de status de conexão.
// Contrato: WS /ws/conversations/{conversation_id}?token=<jwt>
// Envio: {type: "message", content: "texto"}
// Recebimento: {type: "message", data: {id, conversation_id, sender_id, content, created_at}}
// Erro: {type: "error", data: {code, message}}

import { authService } from './authService.js';

const WS_BASE_URL = window.location.hostname === 'localhost' || window.location.hostname === '127.0.0.1'
  ? 'ws://localhost:8000'
  : 'wss://bip-chat.onrender.com';
const RECONNECT_BASE_DELAY = 1000;
const MAX_RECONNECT_DELAY = 30000;
const HEARTBEAT_INTERVAL = 25000;

export class WsConnection {
  constructor(conversationId, token, onMessage, onError, onStatusChange) {
    this.conversationId = conversationId;
    this.token = token;
    this.onMessage = onMessage;
    this.onError = onError;
    this.onStatusChange = onStatusChange;
    this.ws = null;
    this.status = 'disconnected'; // connecting | connected | disconnected | reconnecting
    this.reconnectAttempts = 0;
    this.reconnectTimer = null;
    this.heartbeatTimer = null;
    this.shouldReconnect = true;
    this.sessionToken = null;
  }

  connect() {
    if (this.ws && (this.ws.readyState === WebSocket.OPEN || this.ws.readyState === WebSocket.CONNECTING)) {
      return;
    }

    this.status = 'connecting';
    this._notifyStatus();

    const url = `${WS_BASE_URL}/ws/conversations/${this.conversationId}?token=${encodeURIComponent(this.token)}`;

    try {
      this.ws = new WebSocket(url);
    } catch (err) {
      this.status = 'disconnected';
      this._notifyStatus();
      this._scheduleReconnect();
      return;
    }

    this.ws.onopen = () => {
      this.status = 'connected';
      this.reconnectAttempts = 0;
      this._notifyStatus();
      this._startHeartbeat();
    };

    this.ws.onmessage = (event) => {
      try {
        const data = JSON.parse(event.data);
        if (data.type === 'message') {
          this.onMessage?.(data.data);
        } else if (data.type === 'error') {
          this.onError?.(data.data);
        }
      } catch (_) {}
    };

    this.ws.onclose = (event) => {
      this._stopHeartbeat();
      this.ws = null;

      if (event.code === 1008 && !this.shouldReconnect) {
        this.status = 'disconnected';
        this._notifyStatus();
        return;
      }

      if (event.code === 1008) {
        this.onError?.({ code: 'SESSION_REVOKED', message: 'Sessão expirada ou usuário removido da conversa' });
      }

      if (this.shouldReconnect) {
        this.status = 'reconnecting';
        this._notifyStatus();
        this._scheduleReconnect();
      } else {
        this.status = 'disconnected';
        this._notifyStatus();
      }
    };

    this.ws.onerror = (err) => {
      this.onError?.({ code: 'WS_ERROR', message: 'Erro de conexão WebSocket' });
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

  send(content) {
    if (!this.ws || this.ws.readyState !== WebSocket.OPEN) {
      return { success: false, error: 'WebSocket não conectado' };
    }
    this.ws.send(JSON.stringify({ type: 'message', content }));
    return { success: true };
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
    this._notifyStatus();
  }

  _notifyStatus() {
    this.onStatusChange?.({
      conversationId: this.conversationId,
      status: this.status,
      reconnectAttempts: this.reconnectAttempts,
    });
  }
}

export class WsClient {
  constructor() {
    this.connections = new Map(); // conversationId -> WsConnection
    this.token = null;
  }

  setToken(token) {
    this.token = token;
  }

  _getOrCreate(conversationId, onMessage, onError, onStatusChange) {
    let conn = this.connections.get(conversationId);
    if (!conn) {
      conn = new WsConnection(conversationId, this.token, onMessage, onError, onStatusChange);
      this.connections.set(conversationId, conn);
    } else {
      conn.onMessage = onMessage;
      conn.onError = onError;
      conn.onStatusChange = onStatusChange;
      conn.token = this.token;
    }
    return conn;
  }

  connect(conversationId, onMessage, onError, onStatusChange) {
    const conn = this._getOrCreate(conversationId, onMessage, onError, onStatusChange);
    conn.connect();
    return conn;
  }

  disconnect(conversationId) {
    const conn = this.connections.get(conversationId);
    if (conn) {
      conn.close();
      this.connections.delete(conversationId);
    }
  }

  disconnectAll() {
    this.connections.forEach((conn) => conn.close());
    this.connections.clear();
  }

  send(conversationId, content) {
    const conn = this.connections.get(conversationId);
    if (!conn) {
      return { success: false, error: 'WebSocket não conectado para esta conversa' };
    }
    return conn.send(content);
  }

  getStatus(conversationId) {
    const conn = this.connections.get(conversationId);
    if (!conn) {
      return { status: 'disconnected', reconnectAttempts: 0 };
    }
    return { status: conn.status, reconnectAttempts: conn.reconnectAttempts };
  }

  isConnected(conversationId) {
    const conn = this.connections.get(conversationId);
    return Boolean(conn && conn.status === 'connected');
  }
}

export const wsClient = new WsClient();
