// Bip Chat — API: Contratos confirmados
// Endereços, métodos e formatos extraídos diretamente do código do backend.
// Nenhum endpoint é inventado. Todos correspondem a rotas existentes.
// Este arquivo serve de referência para integração futura (Blocos 5-7).

export const API_BASE_URL = window.location.hostname === 'localhost' || window.location.hostname === '127.0.0.1'
  ? ''
  : 'https://bip-chat.onrender.com';

// =====================================================================
// AUTENTICAÇÃO
// =====================================================================
export const AUTH = {
  LOGIN: { method: 'POST', path: '/users/login', bodyType: 'form' },
  REGISTER: { method: 'POST', path: '/users/register', bodyType: 'json' },
  REFRESH: { method: 'POST', path: '/users/refresh', auth: 'header' },
};

// =====================================================================
// USUÁRIOS E PERFIL
// =====================================================================
export const USER = {
  LIST: { method: 'GET', path: '/users/' },
  SEARCH: (q) => ({ method: 'GET', path: `/users/search?q=${encodeURIComponent(q)}` }),
  ME: { method: 'GET', path: '/profile/me' },
  UPDATE_ME: { method: 'PATCH', path: '/profile/me', bodyType: 'json' },
  PUBLIC: (userId) => ({ method: 'GET', path: `/profile/${encodeURIComponent(userId)}` }),
  AVATAR_UPLOAD: { method: 'POST', path: '/profile/me/avatar', bodyType: 'form' },
  AVATAR_REMOVE: { method: 'DELETE', path: '/profile/me/avatar' },
  BANNER_UPLOAD: { method: 'POST', path: '/profile/me/banner', bodyType: 'form' },
  BANNER_REMOVE: { method: 'DELETE', path: '/profile/me/banner' },
  PASSWORD: { method: 'PATCH', path: '/profile/me/password', bodyType: 'json' },
};

// =====================================================================
// CONVERSAS PRIVADAS
// =====================================================================
export const CONVERSATION = {
  LIST: { method: 'GET', path: '/conversations/' },
  CREATE: { method: 'POST', path: '/conversations/', bodyType: 'json' },
  GET: (id) => ({ method: 'GET', path: `/conversations/${id}` }),
  EXISTING: (otherUserId) => ({ method: 'GET', path: `/conversations/existing/${encodeURIComponent(otherUserId)}` }),
  MESSAGES: (id) => ({ method: 'GET', path: `/conversations/${id}/messages` }),
  SEND_MESSAGE: (id) => ({ method: 'POST', path: `/conversations/${id}/messages`, bodyType: 'json' }),
};

// =====================================================================
// GRUPOS
// =====================================================================
export const GROUP = {
  LIST: { method: 'GET', path: '/groups/' },
  CREATE: { method: 'POST', path: '/groups/', bodyType: 'json' },
  GET: (id) => ({ method: 'GET', path: `/groups/${id}` }),
  UPDATE: (id) => ({ method: 'PATCH', path: `/groups/${id}`, bodyType: 'json' }),
  MEMBERS: (id) => ({ method: 'GET', path: `/groups/${id}/members` }),
  ADD_MEMBER: (id) => ({ method: 'POST', path: `/groups/${id}/members`, bodyType: 'json' }),
  REMOVE_MEMBER: (id, userId) => ({ method: 'DELETE', path: `/groups/${id}/members/${userId}` }),
  CHANGE_ROLE: (id, userId) => ({ method: 'PATCH', path: `/groups/${id}/members/${userId}/role`, bodyType: 'json' }),
  LEAVE: (id) => ({ method: 'POST', path: `/groups/${id}/leave` }),
};

// =====================================================================
// CANAIS DE TEXTO
// =====================================================================
export const CHANNEL = {
  LIST: (groupId) => ({ method: 'GET', path: `/groups/${groupId}/channels` }),
  CREATE: (groupId) => ({ method: 'POST', path: `/groups/${groupId}/channels`, bodyType: 'json' }),
  GET: (id) => ({ method: 'GET', path: `/channels/${id}` }),
  UPDATE: (id) => ({ method: 'PATCH', path: `/channels/${id}`, bodyType: 'json' }),
  DELETE: (id) => ({ method: 'DELETE', path: `/channels/${id}` }),
};

// =====================================================================
// CONVITES DE GRUPO
// =====================================================================
export const INVITATION = {
  SEND: (groupId) => ({ method: 'POST', path: `/groups/${groupId}/invitations`, bodyType: 'json' }),
  LIST_PENDING: { method: 'GET', path: '/groups/invitations/pending' },
  RESPOND: (id) => ({ method: 'POST', path: `/invitations/${encodeURIComponent(id)}/respond`, bodyType: 'json' }),
  DELETE: (id) => ({ method: 'DELETE', path: `/invitations/${encodeURIComponent(id)}` }),
};

// =====================================================================
// AMIZADES
// =====================================================================
export const FRIENDSHIP = {
  SEND: (userId) => ({ method: 'POST', path: `/friendships/${userId}`, bodyType: 'json' }),
  ACCEPT: (id) => ({ method: 'POST', path: `/friendships/${id}/accept`, bodyType: 'json' }),
  DECLINE: (id) => ({ method: 'POST', path: `/friendships/${id}/decline`, bodyType: 'json' }),
  CANCEL: (id) => ({ method: 'DELETE', path: `/friendships/${id}/cancel` }),
  REMOVE: (id) => ({ method: 'DELETE', path: `/friendships/${id}/remove` }),
  STATUS: (userId) => ({ method: 'GET', path: `/friendships/status/${userId}` }),
};

// =====================================================================
// NOTIFICAÇÕES
// =====================================================================
export const NOTIFICATION = {
  LIST: { method: 'GET', path: '/notifications' },
  UNREAD_COUNT: { method: 'GET', path: '/notifications/unread-count' },
  MARK_READ: (id) => ({ method: 'POST', path: `/notifications/${id}/read`, bodyType: 'json' }),
  MARK_ALL_READ: { method: 'POST', path: '/notifications/read-all', bodyType: 'json' },
  DELETE: (id) => ({ method: 'DELETE', path: `/notifications/${id}` }),
};

// =====================================================================
// WEBSOCKET
// =====================================================================
export const WS = {
  NOTIFICATIONS: (token) => `/ws/notifications?token=${encodeURIComponent(token)}`,
  CONVERSATION: (conversationId, token) => `/ws/conversations/${conversationId}?token=${encodeURIComponent(token)}`,
};

// =====================================================================
// PERMISSÕES (regras de negócio do backend)
// =====================================================================
export const PERMISSION = {
  ONLY_OWNER: 'OWNER',
  OWNER_OR_ADMIN: ['OWNER', 'ADMIN'],
  MEMBER: 'MEMBER',
};
