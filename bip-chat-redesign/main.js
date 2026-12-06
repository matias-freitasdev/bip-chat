// Bip Chat — Main: Ponto de entrada da aplicação
// Inicializa autenticação, store, componentes, navegação e renderização.
// Fluxo: autenticação primeiro -> aplicação principal.
// Integração real com backend via apiClient, conversationService, groupService, channelService, wsClient.

import { store } from './core/store.js';
import { soundManager } from './core/soundManager.js';
import { authService } from './core/authService.js';
import { GlobalRail } from './components/globalRail.js';
import { ContextSidebar } from './components/contextSidebar.js';
import { MainStage } from './components/mainStage.js';
import { AuthView } from './views/authView.js';
import { ConversationView } from './views/conversationView.js';
import { GroupView } from './views/groupView.js';
import { FriendshipView } from './views/friendshipView.js';
import { GroupInvitationView } from './views/groupInvitationView.js';
import { conversationService } from './services/conversationService.js';
import { groupService } from './services/groupService.js';
import { channelService } from './services/channelService.js';
import { friendshipService } from './services/friendshipService.js';
import { groupInvitationService } from './services/groupInvitationService.js';
import { notificationService } from './services/notificationService.js';
import { notificationWsService } from './services/notificationWsService.js';
import { wsClient } from './core/wsClient.js';
import { createToast } from './components/uiPrimitives.js';
import { loadDemoDataIntoStore } from './demo/demoFixture.js';
import { friendshipWsService, initFriendshipWs } from './core/friendshipWsService.js';

// Seleção de elementos DOM
const appEl = document.getElementById('app');
const railContainer = document.getElementById('rail-container');
const sidebarContainer = document.getElementById('sidebar-container');
const stageContainer = document.getElementById('stage-container');
const authContainer = document.getElementById('auth-container');
const mobileToggle = document.getElementById('mobileMenuToggle');
const backdrop = document.getElementById('backdrop');

let railInstance = null;
let sidebarInstance = null;
let stageInstance = null;
let authViewInstance = null;
let conversationViewInstance = null;
let groupViewInstance = null;
let friendshipViewInstance = null;
let groupInvitationViewInstance = null;
let notificationViewInstance = null;
let settingsViewInstance = null;
let appRendered = false;

function init() {
  console.log('[TRACE] init() iniciou');
  syncAuthToStore();

  console.log('[TRATE] authService.isAuthenticated antes do subscribe:', authService.isAuthenticated);
  console.log('[TRACE] authService.accessToken:', authService.accessToken);
  console.log('[TRACE] authService.refreshToken:', authService.refreshToken);
  console.log('[TRACE] authService.user:', authService.user);

  authService.subscribe((authState) => {
    console.log('[TRACE] subscribe callback executado');
    console.log('[TRACE]   authState.isAuthenticated:', authState.isAuthenticated);
    console.log('[TRACE]   appRendered:', appRendered);
    syncAuthToStore();
    if (authState.isAuthenticated && !appRendered) {
      console.log('[TRACE]   -> Chamando renderApp() via subscribe');
      renderApp();
    } else if (!authState.isAuthenticated && appRendered) {
      console.log('[TRACE]   -> Chamando renderAuth() via subscribe');
      notificationWsService.close();
      renderAuth();
    } else {
      console.log('[TRACE]   -> Nenhuma ação tomada');
    }
  });

  console.log('[TRACE] Chamando restoreSession()...');
  authService.restoreSession().then((result) => {
    console.log('[TRACE] restoreSession() resolved:', JSON.stringify(result));
    if (!result.success && !appRendered) {
      console.log('[TRACE]   -> Chamando renderAuth() via restoreSession');
      renderAuth();
    } else {
      console.log('[TRACE]   -> restoreSession bem-sucedido, não chamando renderAuth');
    }
  }).catch((err) => {
    console.error('[TRACE] restoreSession() rejeitado:', err);
    if (!authService.isAuthenticated && !appRendered) {
      renderAuth();
    }
  });

  // Garantir que a tela de login apareça mesmo se restoreSession não resolver
  if (!authService.isAuthenticated && !appRendered) {
    renderAuth();
  }

  if (mobileToggle && backdrop) {
    mobileToggle.addEventListener('click', toggleRailDrawer);
    backdrop.addEventListener('click', closeAllDrawers);
  }

  console.log('Bip Chat Redesign — inicializado. Bloco 7 — Notificações e Configurações.');

  // Inicializar service de amizades via WebSocket/Socket.IO para atualizações em tempo real
  // Isso será conectado quando o usuário se autenticar (via authService.subscribe em init())
  initFriendshipWs();

  window.closeAllDrawers = closeAllDrawers;
}

function syncAuthToStore() {
  const state = authService.getState();
  store.setState({
    isAuthenticated: state.isAuthenticated,
    currentUser: state.user,
    auth: {
      isAuthenticated: state.isAuthenticated,
      user: state.user,
      accessToken: state.accessToken,
      refreshToken: state.refreshToken,
      loading: state.loading,
      error: state.error,
    },
  });
}

function renderAuth() {
  console.log('[TRACE] renderAuth() chamado');
  appRendered = false;
  authContainer.innerHTML = '';

  if (authViewInstance) {
    authViewInstance.destroy();
  }

  authViewInstance = new AuthView({
    onAuthenticated: (user) => {
      console.log('[TRACE] onAuthenticated executado com user:', user);
      loadDemoDataIntoStore(store);
      renderApp();
      soundManager.play('button-click');
    },
  });
  authContainer.appendChild(authViewInstance.render());
}

async function renderApp() {
  console.log('[TRACE] renderApp() chamado');
  appRendered = true;
  authContainer.innerHTML = '';

  // Carregar dados reais do backend após autenticação
  try {
    await conversationService.listConversations();
  } catch (_) {}

  try {
    await groupService.listGroups();
  } catch (_) {}

  // Restaurar configurações locais (som, tema, notificações desktop)
  try {
    const raw = localStorage.getItem('bip_chat_settings');
    if (raw) {
      const parsed = JSON.parse(raw);
      store.setState({ settings: { ...store.state.settings, ...parsed } });
      soundManager.setEnabled(Boolean(parsed.soundEnabled));
    }
  } catch (_) {}

  // Conectar WebSocket de notificações (independente das conversas)
  try {
    notificationWsService.setToken(authService.accessToken);
    notificationWsService.connect();
    notificationWsService.subscribe((event) => {
      if (event.type === 'session_expired') {
        authService.logout();
        createToast({ message: 'Sessão expirada. Faça login novamente.', type: 'error' });
      }
    });
  } catch (_) {}

  // Montar estrutura no DOM
  appEl.innerHTML = '';
  appEl.appendChild(railContainer);
  appEl.appendChild(sidebarContainer);
  appEl.appendChild(stageContainer);

  // Instanciar componentes
  railInstance = new GlobalRail({
    onSectionChange: handleSectionChange,
    currentUser: store.state.currentUser,
  });
  railContainer.appendChild(railInstance.render());

  sidebarInstance = new ContextSidebar({
    onGroupSelect: handleGroupSelect,
    onChannelSelect: handleChannelSelect,
    onDmSelect: handleDmSelect,
    onFriendSelect: handleFriendSelect,
    onCreateGroup: handleCreateGroup,
    onCreateChannel: handleCreateChannel,
    currentUser: store.state.currentUser,
  });
  sidebarContainer.appendChild(sidebarInstance.render());

  stageInstance = new MainStage({
    onSendMessage: handleSendMessage,
    onChannelSelect: handleChannelSelect,
    currentUser: store.state.currentUser,
  });
  stageContainer.appendChild(stageInstance.render());

  syncFromStore();

  store.subscribe(() => {
    syncFromStore();
  });

  console.log('Bip Chat Redesign — aplicação principal renderizada.');
}

function toggleRailDrawer() {
  const railEl = document.getElementById('globalRail');
  const isOpen = railEl.classList.toggle('open');
  backdrop.classList.toggle('visible', isOpen);
}

function closeAllDrawers() {
  const railEl = document.getElementById('globalRail');
  const sidebarEl = document.getElementById('contextSidebar');
  if (railEl) railEl.classList.remove('open');
  if (sidebarEl) sidebarEl.classList.remove('open');
  if (backdrop) backdrop.classList.remove('visible');
}

async function syncFromStore() {
  const state = store.state;
  const user = state.currentUser;

  if (railInstance) {
    railInstance.updateCurrentUser(user);
    railInstance.setActive(state.section);
    railContainer.innerHTML = '';
    railContainer.appendChild(railInstance.render());
  }

  if (sidebarInstance) {
    sidebarInstance.updateCurrentUser(user);
    sidebarInstance.setSection(state.section);
    sidebarInstance.setGroups(state.groups);
    sidebarInstance.setActiveGroup(state.activeGroupId);
    sidebarInstance.setActiveChannel(state.activeChannelId);
    sidebarInstance.setActiveDmId(state.activeDmId);
    sidebarContainer.innerHTML = '';
    sidebarContainer.appendChild(sidebarInstance.render());
  }

  if (stageInstance) {
    stageInstance.updateCurrentUser(user);
    stageInstance.setView(state.section);

    stageContainer.innerHTML = '';
    stageContainer.appendChild(stageInstance.render());
  }
}

function handleSectionChange(sectionId) {
  // Desconectar WS da conversa anterior ao sair
  if (stateHasActiveConversation()) {
    conversationService.disconnectWebSocket(store.state.activeConversationId);
  }

  store.setState({
    section: sectionId,
    activeChannelId: null,
    activeDmId: null,
    activeConversationId: null,
  });
  soundManager.play('button-click');
  closeAllDrawers();

  // Carregar dados da nova seção
  if (sectionId === 'dms') {
    conversationService.listConversations().catch(_ => {});
  }
  if (sectionId === 'groups') {
    groupService.listGroups().catch(_ => {});
  }
  if (sectionId === 'friends') {
    friendshipService.listFriendships().catch(_ => {});
    friendshipService.listReceivedRequests().catch(_ => {});
    friendshipService.listSentRequests().catch(_ => {});
  }
  if (sectionId === 'invitations') {
    groupInvitationService.listPendingInvitations().catch(_ => {});
  }
  if (sectionId === 'notifications') {
    notificationService.list().catch(_ => {});
    notificationService.getUnreadCount().catch(_ => {});
  }
  if (sectionId === 'settings') {
    // Configurações são locais; apenas garantir que o store esteja atualizado
    try {
      const raw = localStorage.getItem('bip_chat_settings');
      if (raw) {
        const parsed = JSON.parse(raw);
        store.setState({ settings: { ...store.state.settings, ...parsed } });
      }
    } catch (_) {}
  }
}

function stateHasActiveConversation() {
  return Boolean(store.state.activeConversationId);
}

async function handleGroupSelect(group) {
  // Desconectar WS anterior
  if (store.state.activeConversationId) {
    conversationService.disconnectWebSocket(store.state.activeConversationId);
  }

  store.setState({
    section: 'groups',
    activeGroupId: group.id,
    activeChannelId: null,
    activeDmId: null,
    activeConversationId: null,
  });
  soundManager.play('button-click');
  closeAllDrawers();

  try {
    await channelService.listChannels(group.id);
  } catch (_) {}
}

async function handleChannelSelect(channel) {
  // Desconectar WS anterior
  if (store.state.activeConversationId) {
    conversationService.disconnectWebSocket(store.state.activeConversationId);
  }

  store.setState({
    section: 'groups',
    activeChannelId: channel.id,
    activeDmId: null,
    activeConversationId: channel.conversation_id,
  });
  soundManager.play('button-click');
  closeAllDrawers();

  // Carregar histórico do canal
  try {
    await conversationService.loadMessages(channel.conversation_id, 50, 0);
    conversationService.connectWebSocket(
      channel.conversation_id,
      (msg) => { soundManager.play('message-received'); },
      (err) => { createToast({ message: err.message || 'Erro WebSocket', type: 'error' }); },
      (status) => { store.setState({ wsConnected: status.status === 'connected' }); }
    );
  } catch (_) {}
}

async function handleDmSelect(dm) {
  // Desconectar WS anterior
  if (store.state.activeConversationId) {
    conversationService.disconnectWebSocket(store.state.activeConversationId);
  }

  store.setState({
    section: 'dms',
    activeDmId: dm.id,
    activeChannelId: null,
    activeGroupId: null,
    activeConversationId: dm.id,
  });
  soundManager.play('button-click');
  closeAllDrawers();

  // Carregar histórico da DM
  try {
    await conversationService.loadMessages(dm.id, 50, 0);
    conversationService.connectWebSocket(
      dm.id,
      (msg) => { soundManager.play('message-received'); },
      (err) => { createToast({ message: err.message || 'Erro WebSocket', type: 'error' }); },
      (status) => { store.setState({ wsConnected: status.status === 'connected' }); }
    );
  } catch (_) {}
}

function handleFriendSelect(friend) {
  const dm = store.state.dms.find((d) => d.other_user_id === friend.id || d.id === friend.id || d.user_id === friend.id);
  if (dm) {
    handleDmSelect(dm);
  } else {
    createToast({ message: 'Não há conversa direta com este usuário ainda.', type: 'info' });
  }
  soundManager.play('button-click');
  closeAllDrawers();
}

function handleCreateGroup() {
  const name = prompt('Nome do novo grupo:');
  if (!name || !name.trim()) return;
  createToast({ message: 'Grupo será criado via integração real.', type: 'info' });
}

function handleCreateChannel(group) {
  const name = prompt('Nome do novo canal:');
  if (!name || !name.trim()) return;
  createToast({ message: 'Canal será criado via integração real.', type: 'info' });
}

async function handleSendMessage(content) {
  const conversationId = store.state.activeConversationId || store.state.activeChannelId || store.state.activeDmId;
  if (!conversationId) {
    createToast({ message: 'Selecione uma conversa ou canal primeiro.', type: 'error' });
    return;
  }
  try {
    await conversationService.sendMessage(conversationId, content);
    soundManager.play('message-sent');
  } catch (err) {
    createToast({ message: err.message || 'Erro ao enviar mensagem', type: 'error' });
  }
}

if (document.readyState === 'loading') {
  document.addEventListener('DOMContentLoaded', init);
} else {
  init();
}
