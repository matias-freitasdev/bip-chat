// Testes do isolamento do overlay de perfil (BipProfileOverlay).
// Executar com:
//   node --test tests/frontend/profile_overlay.test.mjs
//
// O bloco testado é extraído de veja.html (mesma lógica de produção).

import test from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { fileURLToPath } from 'node:url';
import { dirname, join } from 'node:path';
import vm from 'node:vm';

const here = dirname(fileURLToPath(import.meta.url));
const html = readFileSync(join(here, '..', '..', 'veja.html'), 'utf8');

const START = '// ==== BIP_PROFILE_OVERLAY_START ====';
const END = '// ==== BIP_PROFILE_OVERLAY_END ====';
const start = html.indexOf(START);
const end = html.indexOf(END);
assert.ok(start >= 0 && end > start, 'bloco BIP_PROFILE_OVERLAY não encontrado em veja.html');

const context = vm.createContext({ window: {} });
vm.runInContext(html.slice(start, end), context, {
  filename: 'veja.html#BipProfileOverlay',
});
const { signature, createSync } = context.window.BipProfileOverlay;

const makeState = (overrides = {}) => ({
  profileView: 8,
  profileViewData: {
    id: 8,
    displayName: 'Bia',
    avatarUrl: '/uploads/avatars/a.png',
    bannerUrl: '/uploads/banners/b.mp4',
    bannerIsVideo: true,
  },
  profileViewRoles: [{ id: 1, name: 'Dev' }],
  searchResults: [],
  friends: [],
  usersLookup: {
    8: { id: 8, displayName: 'Bia', avatarUrl: '/uploads/avatars/a.png' },
  },
  session: {
    user: { id: 1, displayName: 'Ana', avatarUrl: null, bannerUrl: null },
  },
  pendingAvatar: null,
  pendingBanner: null,
  pendingBannerIsVideo: null,
  // Ruído irrelevante para o overlay:
  conversations: [],
  notifications: [],
  typingUsers: {},
  notificationUnreadCount: 0,
  wsStatus: 'connected',
  isLoading: false,
  ...overrides,
});

const createFakeRoot = () => ({
  _html: '',
  writes: 0,
  set innerHTML(value) {
    this._html = value;
    this.writes += 1;
  },
  get innerHTML() {
    return this._html;
  },
});

test('1. mensagens, notificações, typing e polling não mudam a assinatura', () => {
  const base = signature(makeState());
  const noisy = signature(
    makeState({
      conversations: [{ id: 8, messages: [{ id: 1, content: 'oi' }] }],
      notifications: [{ id: 99 }],
      notificationUnreadCount: 7,
      typingUsers: { 8: { 1: { name: 'Ana' } } },
      wsStatus: 'reconnecting',
      isLoading: true,
      selectedConversationId: 8,
    })
  );

  assert.equal(noisy, base);
});

test('2. alteração de avatar muda a assinatura', () => {
  const base = signature(makeState());
  const changed = signature(
    makeState({
      profileViewData: { ...makeState().profileViewData, avatarUrl: '/uploads/avatars/novo.png' },
    })
  );
  assert.notEqual(changed, base);
});

test('3. alteração de banner (inclusive vídeo) muda a assinatura', () => {
  const base = signature(makeState());
  const changed = signature(
    makeState({
      profileViewData: {
        ...makeState().profileViewData,
        bannerUrl: '/uploads/banners/novo.mp4',
        bannerIsVideo: true,
      },
    })
  );
  assert.notEqual(changed, base);
});

test('4. alteração de roles muda a assinatura', () => {
  const base = signature(makeState());
  const changed = signature(
    makeState({ profileViewRoles: [{ id: 1, name: 'Dev' }, { id: 2, name: 'Admin' }] })
  );
  assert.notEqual(changed, base);
});

test('5. trocar de perfil muda a assinatura', () => {
  const base = signature(makeState());
  const other = signature(
    makeState({
      profileView: 9,
      profileViewData: { id: 9, displayName: 'Caio', avatarUrl: null, bannerUrl: null },
      usersLookup: { 9: { id: 9, displayName: 'Caio' } },
    })
  );
  assert.notEqual(other, base);
});

test('6. perfil fechado ou sessão ausente resulta em "closed"', () => {
  assert.equal(signature(makeState({ profileView: null })), 'closed');
  assert.equal(signature(makeState({ session: null })), 'closed');
  assert.equal(signature(null), 'closed');
});

test('7. pré-visualização de banner pendente muda a assinatura', () => {
  const base = signature(makeState());
  const changed = signature(makeState({ pendingBanner: 'data:image/png;base64,x', pendingBannerIsVideo: false }));
  assert.notEqual(changed, base);
});

test('8. alteração do próprio usuário logado muda a assinatura', () => {
  const base = signature(makeState());
  const changed = signature(
    makeState({ session: { user: { id: 1, displayName: 'Ana', avatarUrl: '/uploads/avatars/ana.png' } } })
  );
  assert.notEqual(changed, base);
});

test('9. alteração do usuário resolvido no lookup muda a assinatura', () => {
  const base = signature(makeState());
  const changed = signature(
    makeState({
      usersLookup: { 8: { id: 8, displayName: 'Bia', avatarUrl: '/uploads/avatars/outro.png' } },
    })
  );
  assert.notEqual(changed, base);
});

test('10. createSync não atualiza o DOM para mudanças irrelevantes', () => {
  const root = createFakeRoot();
  let renders = 0;
  const sync = createSync({
    getRoot: () => root,
    render: (state) => {
      renders += 1;
      return `perfil-${state.profileView}`;
    },
  });

  const first = sync(makeState());
  assert.equal(first.updated, true);
  assert.equal(root.writes, 1);
  assert.equal(renders, 1);
  assert.equal(root.innerHTML, 'perfil-8');

  // Mensagem/notificação/typing/unread: nenhum toque no DOM nem no render.
  const second = sync(
    makeState({
      conversations: [{ id: 8, messages: [{ id: 1 }] }],
      typingUsers: { 8: {} },
      notificationUnreadCount: 3,
    })
  );
  assert.equal(second.updated, false);
  assert.equal(root.writes, 1);
  assert.equal(renders, 1);

  // Banner novo: atualiza.
  const third = sync(
    makeState({
      profileViewData: { ...makeState().profileViewData, bannerUrl: '/uploads/banners/novo.mp4' },
    })
  );
  assert.equal(third.updated, true);
  assert.equal(root.writes, 2);
  assert.equal(renders, 2);
});

test('11. trocar de perfil atualiza o conteúdo', () => {
  const root = createFakeRoot();
  const sync = createSync({
    getRoot: () => root,
    render: (state) => `perfil-${state.profileView}`,
  });

  sync(makeState());
  const switched = sync(
    makeState({
      profileView: 9,
      profileViewData: { id: 9, displayName: 'Caio' },
      usersLookup: { 9: { id: 9, displayName: 'Caio' } },
    })
  );

  assert.equal(switched.updated, true);
  assert.equal(root.innerHTML, 'perfil-9');
});

test('12. fechar limpa o overlay e reabrir volta a renderizar', () => {
  const root = createFakeRoot();
  let renders = 0;
  const sync = createSync({
    getRoot: () => root,
    render: () => {
      renders += 1;
      return 'conteudo';
    },
  });

  sync(makeState());
  assert.equal(root.innerHTML, 'conteudo');

  const closed = sync(makeState({ profileView: null }));
  assert.equal(closed.updated, true);
  assert.equal(root.innerHTML, '');
  assert.equal(renders, 1, 'fechar não chama o render');

  const reopened = sync(makeState());
  assert.equal(reopened.updated, true);
  assert.equal(root.innerHTML, 'conteudo');
  assert.equal(renders, 2);
});

test('13. container ausente não consome a assinatura (tenta de novo)', () => {
  let root = null;
  const sync = createSync({ getRoot: () => root, render: () => 'x' });

  assert.equal(sync(makeState()).updated, false);

  root = createFakeRoot();
  const retried = sync(makeState());
  assert.equal(retried.updated, true);
  assert.equal(root.innerHTML, 'x');
});

test('14. integração: container persistente fora de #app e assinatura via renderAll', () => {
  const appIndex = html.indexOf('id="app"');
  const rootIndex = html.indexOf('id="profile-overlay-root"');
  assert.ok(appIndex >= 0 && rootIndex > appIndex, 'root deve existir depois de #app');

  // O overlay não é mais injetado no innerHTML do renderApp.
  assert.equal(html.includes('profileOverlayHtml'), false);

  // A reatividade passa pelo renderAll (renderApp + sync do overlay).
  assert.ok(html.includes('store.subscribe(renderAll)'));
});
