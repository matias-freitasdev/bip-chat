// Bip Chat — API: Adaptadores de integração
// Funções de chamada ao backend baseadas nos contratos confirmados.
// ESTA ETAPA (Bloco 2) não implementa integração completa.
// As funções abaixo estão definidas para referência futura.
// Quando o backend estiver disponível e autenticado, estas funções
// devem ser usadas para comunicação real. Dados de exibição usam
// exclusivamente demoFixture.js (marcado como fictício).

// Utilitário de requisição com cabeçalho Bearer JWT
const getToken = () => {
  try {
    return localStorage.getItem('bip_chat_token') || null;
  } catch (_) {
    return null;
  }
};

export async function apiRequest(path, options = {}) {
  const token = getToken();
  const headers = new Headers(options.headers || {});
  if (token && !headers.has('Authorization')) {
    headers.set('Authorization', `Bearer ${token}`);
  }
  const response = await fetch(`${API_BASE_URL}${path}`, {
    ...options,
    headers,
  });
  if (!response.ok) {
    const err = new Error(`Erro ${response.status}`);
    err.status = response.status;
    throw err;
  }
  if (response.status === 204) return null;
  return response.json();
}

// Exportar funções individuais por domínio (stubs para integração futura)
export const authApi = {
  login: async (formData) => apiRequest('/users/login', { method: 'POST', body: formData }),
  register: async (data) => apiRequest('/users/register', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(data) }),
  refresh: async () => apiRequest('/users/refresh', { method: 'POST', headers: { Authorization: `Bearer ${getToken()}` } }),
};

export const userApi = {
  list: () => apiRequest('/users/'),
  search: (q) => apiRequest(`/users/search?q=${encodeURIComponent(q)}`),
  me: () => apiRequest('/profile/me'),
  updateMe: (data) => apiRequest('/profile/me', { method: 'PATCH', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(data) }),
  public: (userId) => apiRequest(`/profile/${encodeURIComponent(userId)}`),
  uploadAvatar: (file) => {
    const fd = new FormData();
    fd.append('file', file);
    return apiRequest('/profile/me/avatar', { method: 'POST', body: fd });
  },
  removeAvatar: () => apiRequest('/profile/me/avatar', { method: 'DELETE' }),
  uploadBanner: (file) => {
    const fd = new FormData();
    fd.append('file', file);
    return apiRequest('/profile/me/banner', { method: 'POST', body: fd });
  },
  removeBanner: () => apiRequest('/profile/me/banner', { method: 'DELETE' }),
  changePassword: (payload) => apiRequest('/profile/me/password', { method: 'PATCH', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(payload) }),
};

export const conversationApi = {
  list: () => apiRequest('/conversations/'),
  create: (data) => apiRequest('/conversations/', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(data) }),
  get: (id) => apiRequest(`/conversations/${id}`),
  existing: (otherUserId) => apiRequest(`/conversations/existing/${encodeURIComponent(otherUserId)}`),
  messages: (id, limit = 50, offset = 0) => apiRequest(`/conversations/${id}/messages?limit=${limit}&offset=${offset}`),
  send: (id, content) => apiRequest(`/conversations/${id}/messages`, { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ content }) }),
};

export const groupApi = {
  list: () => apiRequest('/groups/'),
  create: (data) => apiRequest('/groups/', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(data) }),
  get: (id) => apiRequest(`/groups/${id}`),
  update: (id, data) => apiRequest(`/groups/${id}`, { method: 'PATCH', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(data) }),
  members: (id) => apiRequest(`/groups/${id}/members`),
  addMember: (id, userId) => apiRequest(`/groups/${id}/members`, { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ user_id: userId }) }),
  removeMember: (id, userId) => apiRequest(`/groups/${id}/members/${userId}`, { method: 'DELETE' }),
  changeRole: (id, userId, role) => apiRequest(`/groups/${id}/members/${userId}/role`, { method: 'PATCH', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ role }) }),
  leave: (id) => apiRequest(`/groups/${id}/leave`, { method: 'POST' }),
};

export const channelApi = {
  list: (groupId) => apiRequest(`/groups/${groupId}/channels`),
  create: (groupId, data) => apiRequest(`/groups/${groupId}/channels`, { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(data) }),
  get: (id) => apiRequest(`/channels/${id}`),
  update: (id, data) => apiRequest(`/channels/${id}`, { method: 'PATCH', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(data) }),
  delete: (id) => apiRequest(`/channels/${id}`, { method: 'DELETE' }),
};

export const invitationApi = {
  send: (groupId, data) => apiRequest(`/groups/${groupId}/invitations`, { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(data) }),
  listPending: () => apiRequest('/groups/invitations/pending'),
  respond: (id, accept) => apiRequest(`/invitations/${encodeURIComponent(id)}/respond`, { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ accept }) }),
  delete: (id) => apiRequest(`/invitations/${encodeURIComponent(id)}`, { method: 'DELETE' }),
};

export const friendshipApi = {
  send: (userId) => apiRequest(`/friendships/${userId}`, { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({}) }),
  accept: (id) => apiRequest(`/friendships/${id}/accept`, { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({}) }),
  decline: (id) => apiRequest(`/friendships/${id}/decline`, { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({}) }),
  cancel: (id) => apiRequest(`/friendships/${id}/cancel`, { method: 'DELETE' }),
  remove: (id) => apiRequest(`/friendships/${id}/remove`, { method: 'DELETE' }),
  status: (userId) => apiRequest(`/friendships/status/${userId}`),
};

export const notificationApi = {
  list: () => apiRequest('/notifications'),
  unreadCount: () => apiRequest('/notifications/unread-count'),
  markRead: (id) => apiRequest(`/notifications/${id}/read`, { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({}) }),
  markAllRead: () => apiRequest('/notifications/read-all', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({}) }),
  delete: (id) => apiRequest(`/notifications/${id}`, { method: 'DELETE' }),
};
