// Bip Chat — Core: Store de estado reativo
// Gerenciamento centralizado de estado com sistema de inscrição (subscribe).

export const createStore = (initialState = {}) => {
  let state = { ...initialState };
  const subscribers = new Set();

  return {
    get state() {
      return state;
    },
    setState(partial) {
      state = { ...state, ...partial };
      subscribers.forEach((fn) => {
        try { fn(state); } catch (_) {}
      });
    },
    subscribe(fn) {
      subscribers.add(fn);
      return () => {
        subscribers.delete(fn);
      };
    },
    reset() {
      state = { ...initialState };
      subscribers.forEach((fn) => {
        try { fn(state); } catch (_) {}
      });
    },
  };
};

export const store = createStore({
  currentUser: null,
  isAuthenticated: false,
  isLoading: false,
  error: null,
  section: 'home', // home | dms | groups | friends | notifications | settings
  groups: [],
  channels: [],
  dms: [],
  friends: [],
  activeGroupId: null,
  activeChannelId: null,
  activeDmId: null,
  activeConversationId: null,
  messages: [],
  notifications: [],
  unreadCount: 0,
  sidebarOpen: false,
  modalOpen: false,
  // Autenticação
  auth: {
    isAuthenticated: false,
    user: null,
    accessToken: null,
    refreshToken: null,
    loading: false,
    error: null,
  },
  // Conversas e mensagens
  conversations: [],
  activeConversationId: null,
  messages: [],
  wsConnected: false,
  // Grupos e canais
  groups: [],
  activeGroupId: null,
  channels: [],
  activeChannelId: null,
  dms: [],
  friends: [],
  notifications: [],
  unreadCount: 0,
  sidebarOpen: false,
  modalOpen: false,
  // Amizades
  friendsList: [],
  requestsReceived: [],
  requestsSent: [],
  friendshipStatusCache: {},
  // Convites de grupo
  groupInvitations: [],
  // Gerenciamento de membros
  groupMembers: [],
  activeGroupMemberManagement: null,
  // Notificações WebSocket
  notificationWsStatus: 'disconnected',
  // Configurações locais (localStorage)
  settings: {
    soundEnabled: true,
    theme: 'dark',
    desktopNotifications: true,
  },
});
