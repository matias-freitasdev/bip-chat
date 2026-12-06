// Bip Chat — Core: Friendship WebSocket Service
// Listens for real-time friendship events via Socket.IO and updates the FriendshipService state.
// Connected with the user's auth token, receives events from the backend.
import { friendshipService } from '../services/friendshipService.js';
import { authService } from './authService.js';

const WS_BASE_URL = window.location.hostname === 'localhost' || window.location.hostname === '127.0.0.1'
  ? 'http://localhost:8000'
  : 'https://bip-chat.onrender.com';

export class FriendshipWsService {
  constructor() {
    this.socket = null;
    this.status = 'disconnected'; // connecting | connected | disconnected | reconnecting
    this.reconnectAttempts = 0;
    this.reconnectTimer = null;
    this.shouldReconnect = true;
    this.userId = null;
  }

  getStatus() {
    return { status: this.status, userId: this.userId };
  }

  async connect() {
    const token = authService.accessToken;
    if (!token) {
      this.status = 'disconnected';
      this._notify('error', 'No authentication token');
      return;
    }

    this.status = 'connecting';
    this._notify('status', 'connecting');

    try {
      // Connect to Socket.IO server with token in auth query
      this.socket = io(WS_BASE_URL, {
        auth: {
          token: token,
        },
        transports: ['websocket'],
        reconnection: true,
        reconnectionAttempts: 10,
        reconnectionDelay: 1000,
        reconnectionDelayMax: 5000,
      });

      this.socket.on('connect', () => {
        this.status = 'connected';
        this.reconnectAttempts = 0;
        this.userId = authService.user?.id;
        this._notify('status', 'connected');
        this._notify('connected');
        console.log('[WS] Socket.IO connected for friendship events');
      });

      this.socket.on('disconnect', (reason) => {
        this.status = 'disconnected';
        this._notify('status', 'disconnected', reason);
        this._scheduleReconnect();
        console.log('[WS] Socket.IO disconnected:', reason);
      });

      this.socket.on('connect_error', (err) => {
        this.status = 'disconnected';
        this._notify('error', 'Connection error: ' + err.message);
        this._scheduleReconnect();
        console.log('[WS] Connection error:', err);
      });

      // Listen for friendship-related events
      this._setupEventListeners();

    } catch (err) {
      this.status = 'disconnected';
      this._notify('error', 'Failed to connect: ' + err.message);
      this._scheduleReconnect();
    }
  }

  _setupEventListeners() {
    if (!this.socket) return;

    // Listen for notification:new events from backend
    // Backend emits: sio.emit("notification:new", { type: "friend_request_received", ... }, to=f"user:{user_id}")
    this.socket.on('notification:new', (data) => {
      try {
        const eventType = (data || {}).type;
        console.log('[WS] notification:new received, type:', eventType, data);

        switch (eventType) {
          case 'friend_request_received':
            this._handleFriendRequestReceived(data);
            break;
          case 'friend_request_accepted':
            this._handleFriendRequestAccepted(data);
            break;
          case 'friend_request_declined':
            this._handleFriendRequestDeclined(data);
            break;
          case 'friend_request_cancelled':
            this._handleFriendRequestCancelled(data);
            break;
          case 'friend_removed':
            this._handleFriendshipRemoved(data);
            break;
          default:
            console.log('[WS] Unknown notification:new type:', eventType);
        }
      } catch (err) {
        console.error('[WS] Error processing notification:new:', err);
      }
    });

    // notification:unread_count: unread count update
    this.socket.on('notification:unread_count', (data) => {
      this._handleUnreadCount(data);
    });
  }

  _handleFriendRequestReceived(data) {
    // Backend emits: { type: "friend_request_received", data: { friendship_id, requester_id, addressee_id, requester_username, ... } }
    const eventData = (data && data.data) || data || {};
    // Update the FriendshipService state
    const { friendship_id, requester_id, addressee_id, requester_username } = eventData;

    // Update status cache for both users involved
    const currentUserId = authService.user?.id;
    if (currentUserId) {
      // Update cache for the requester
      friendshipService.statusCache[requester_id] = {
        user_id: requester_id,
        status: 'pending_received',
        friendship_id: friendship_id,
        requester_id: requester_id,
        addressee_id: addressee_id,
      };
      // Update cache for the addressee (current user)
      friendshipService.statusCache[addressee_id] = {
        user_id: addressee_id,
        status: 'pending_sent',
        friendship_id: friendship_id,
        requester_id: requester_id,
        addressee_id: addressee_id,
      };
    }

    // Refresh the FriendshipService state (triggers UI re-render)
    friendshipService._notify();
    this._notify('friend_request_received', data);
  }

  _handleFriendRequestAccepted(data) {
    // Backend emits: { type: "friend_request_accepted", data: { friendship_id, requester_id, addressee_id, ... } }
    const eventData = (data && data.data) || data || {};
    const { friendship_id, requester_id, addressee_id, addressee_username } = eventData;
    const currentUserId = authService.user?.id;

    // Update status cache: both users are now friends
    if (currentUserId) {
      friendshipService.statusCache[requester_id] = {
        user_id: requester_id,
        status: 'accepted',
        friendship_id: friendship_id,
        requester_id: requester_id,
        addressee_id: addressee_id,
      };
      friendshipService.statusCache[addressee_id] = {
        user_id: addressee_id,
        status: 'accepted',
        friendship_id: friendship_id,
        requester_id: requester_id,
        addressee_id: addressee_id,
      };
    }

    friendshipService._notify();
    this._notify('friend_request_accepted', data);
  }

  _handleFriendRequestDeclined(data) {
    // Backend emits: { type: "friend_request_declined", data: { friendship_id, requester_id, addressee_id } }
    const eventData = (data && data.data) || data || {};
    const { friendship_id, requester_id, addressee_id } = eventData;
    const currentUserId = authService.user?.id;

    // Remove from status cache or mark as declined
    if (currentUserId) {
      // Clear cache entries for this friendship
      delete friendshipService.statusCache[requester_id];
      delete friendshipService.statusCache[addressee_id];
    }

    friendshipService._notify();
    this._notify('friend_request_declined', data);
  }

  _handleFriendshipRemoved(data) {
    // Backend emits: { type: "friend_removed", data: { friendship_id, user_id, other_user_id, username } }
    const eventData = (data && data.data) || data || {};
    const { friendship_id, user_id, other_user_id, username } = eventData;
    const currentUserId = authService.user?.id;

    // Remove from status cache
    if (currentUserId) {
      delete friendshipService.statusCache[user_id];
      delete friendshipService.statusCache[other_user_id];
    }

    friendshipService._notify();
    this._notify('friend_removed', data);
  }

  _handleUnreadCount(data) {
    if (data && data.data && typeof data.data.count === 'number') {
      notificationService.unreadCount = data.data.count;
      notificationService._notify();
    }
    this._notify('unread_count', data);
  }

  _notify(event, data) {
    friendshipService._notify();
    // Notify any subscribers of this WS service
    // We can also notify the notificationWsService for unread count
  }

  _scheduleReconnect() {
    if (this.reconnectTimer) {
      clearTimeout(this.reconnectTimer);
    }
    this.reconnectAttempts++;
    const delay = Math.min(1000 * Math.pow(2, this.reconnectAttempts - 1), 30000);
    this.reconnectTimer = setTimeout(() => {
      this.connect();
    }, delay);
  }

  disconnect() {
    this.shouldReconnect = false;
    if (this.reconnectTimer) {
      clearTimeout(this.reconnectTimer);
      this.reconnectTimer = null;
    }
    if (this.socket) {
      this.socket.disconnect();
      this.socket = null;
    }
    this.status = 'disconnected';
    this._notify('status', 'disconnected');
  }
}

// Export singleton instance
export const friendshipWsService = new FriendshipWsService();

// Initialize connection when auth changes
export function initFriendshipWs() {
  // Subscribe to auth changes
  const unsubscribe = authService.subscribe((authState) => {
    if (authState.isAuthenticated && authState.user) {
      // Connect when user authenticates
      friendshipWsService.connect();
    } else {
      // Disconnect when user logs out
      friendshipWsService.disconnect();
    }
  });

  // Return cleanup function
  return unsubscribe;
}