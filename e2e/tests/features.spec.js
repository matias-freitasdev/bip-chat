// Cobertura funcional adicional: cadastro, amigos, grupos/canais/convites,
// notificações, admin/Toc-Toc, ausência de dados demonstrativos e mobile.

const { test, expect } = require('@playwright/test');
const {
  API,
  createUser,
  makeFriends,
  createConversation,
  openApp,
  loginViaUi,
  unique,
  promoteToAdmin,
} = require('../support/app');

async function newLoggedPage(browser, user, options = {}) {
  const context = await browser.newContext(options);
  const page = await context.newPage();
  await loginViaUi(page, user);
  return { context, page };
}

test('E2E-10 cadastro cria conta, entra no app e restaura a sessão ao recarregar', async ({ page }) => {
  const username = unique('cad');
  const email = `${username}@bipchat.dev`;

  await openApp(page);
  await page.click('[data-auth-tab="register"]');
  await expect(page.locator('#auth-register-fields')).toBeVisible();
  await page.fill('#auth-username', username);
  await page.fill('#auth-email', email);
  await page.fill('#auth-name', 'Cadastro E2E');
  await page.fill('#auth-register-password', 'Str0ng!Pass-123');
  await expect(page.locator('#pw-rules li.ok')).toHaveCount(5);
  await page.click('#auth-submit');

  await expect(page.locator('#app-view')).toBeVisible();
  await expect(page.locator('#rail-me-avatar')).toContainText('C');

  // sessionStorage mantém a sessão nesta aba.
  await page.reload();
  await expect(page.locator('#app-view')).toBeVisible();
  await expect(page.locator('#btn-logout')).toBeVisible();
});

test('E2E-11 amigos: busca, pedido, aceite e remoção', async ({ browser, request }) => {
  const alice = await createUser(request, 'fam_a');
  const bob = await createUser(request, 'fam_b');
  const { context: contextA, page: pageA } = await newLoggedPage(browser, alice);
  const { context: contextB, page: pageB } = await newLoggedPage(browser, bob);

  try {
    await pageA.click('[data-nav="friends"]');
    await pageA.click('[data-action="friends-tab"][data-tab="search"]');
    await pageA.fill('#friend-search', bob.username);
    await pageA.click('#btn-friend-search');
    await pageA.locator('[data-action="add-friend"]').first().click();

    await pageB.click('[data-nav="friends"]');
    await expect(pageB.locator('[data-action="accept-friend"]').first()).toBeVisible();
    await pageB.locator('[data-action="accept-friend"]').first().click();

    await pageA.click('[data-nav="friends"]');
    await expect(pageA.locator('#stage')).toContainText(`@${bob.username}`);

    await pageA.locator('[data-action="remove-friend"]').first().click();
    await expect(pageA.locator('#stage')).not.toContainText(`@${bob.username}`);
  } finally {
    await contextA.close();
    await contextB.close();
  }
});

test('E2E-12 grupos: criar, categoria, canal, cargo e entrar por código', async ({ browser, request }) => {
  const owner = await createUser(request, 'grp_owner');
  const guest = await createUser(request, 'grp_guest');
  const { context: contextOwner, page: pageOwner } = await newLoggedPage(browser, owner);
  const { context: contextGuest, page: pageGuest } = await newLoggedPage(browser, guest);

  try {
    await pageOwner.click('[data-nav="groups"]');
    await pageOwner.click('[data-action="create-group"]');
    await pageOwner.fill('#group-name', 'Grupo E2E');
    await pageOwner.fill('#group-description', 'Grupo criado pelo teste');
    await pageOwner.click('[data-modal-form="create-group"] button[type="submit"]');
    await expect(pageOwner.locator('#channel-message-input')).toBeVisible();

    // Categoria
    await pageOwner.click('[data-action="create-category"]');
    await pageOwner.fill('#category-name', 'Avisos');
    await pageOwner.click('[data-modal-form="category"] button[type="submit"]');
    await expect(pageOwner.locator('#sidebar')).toContainText('Avisos');

    // Canal dentro da categoria
    await pageOwner.click('[data-action="create-channel"]');
    await pageOwner.fill('#channel-name', 'avisos-gerais');
    await pageOwner.selectOption('#channel-category', { label: 'Avisos' });
    await pageOwner.click('[data-modal-form="channel"] button[type="submit"]');
    await expect(pageOwner.locator('[data-action="open-channel"]', { hasText: 'avisos-gerais' })).toBeVisible();

    // Código de convite
    await pageOwner.click('[data-action="manage-group"]');
    await expect(pageOwner.locator('#modal-body')).toContainText('Código de convite');
    await pageOwner.click('[data-action="group-regenerate-code"]');
    const codeLocator = pageOwner.locator('#modal-body code.chip').first();
    await expect(codeLocator).not.toHaveText('Sem código ativo');
    const inviteCode = (await codeLocator.innerText()).trim();

    // Cargo personalizado
    await pageOwner.fill('#role-name', 'Moderador');
    await pageOwner.click('[data-modal-form="group-role"] button[type="submit"]');
    await expect(pageOwner.locator('#modal-body')).toContainText('Moderador');
    await pageOwner.locator('#modal-close').click();

    // Convidado entra pelo código
    await pageGuest.click('[data-nav="groups"]');
    await pageGuest.click('[data-action="join-code"]');
    await pageGuest.fill('#join-code-input', inviteCode);
    await expect(pageGuest.locator('#join-code-preview')).toContainText('Grupo E2E');
    await pageGuest.click('[data-modal-form="join-code"] button[type="submit"]');
    await expect(pageGuest.locator('#channel-message-input')).toBeVisible();
    await expect(pageGuest.locator('#sidebar')).toContainText('Grupo E2E');
  } finally {
    await contextOwner.close();
    await contextGuest.close();
  }
});

test('E2E-13 notificações: listar, marcar como lida e excluir', async ({ browser, request }) => {
  const owner = await createUser(request, 'notif_owner');
  const recipient = await createUser(request, 'notif_recipient');
  await makeFriends(request, owner, recipient);
  // Limpa notificações do aceite de amizade para isolar a notificação do convite.
  const recipientAuth = { headers: { Authorization: `Bearer ${recipient.token}` } };
  const previous = await request.get(`${API}/notifications/`, recipientAuth);
  for (const notification of await previous.json()) {
    await request.delete(`${API}/notifications/${notification.id}`, recipientAuth);
  }

  const groupResponse = await request.post(`${API}/groups/`, {
    headers: { Authorization: `Bearer ${owner.token}` },
    data: { name: 'Grupo Notificação' },
  });
  expect(groupResponse.status()).toBe(201);
  const group = await groupResponse.json();
  const inviteResponse = await request.post(`${API}/groups/${group.id}/invitations`, {
    headers: { Authorization: `Bearer ${owner.token}` },
    data: { invitee_id: recipient.id },
  });
  expect(inviteResponse.status()).toBe(201);

  const { context, page } = await newLoggedPage(browser, recipient);
  try {
    await page.click('[data-nav="notifications"]');
    await expect(page.locator('#stage')).toContainText('Novo convite de grupo');
    await expect(page.locator('#notif-badge')).toBeVisible();

    await page.locator('[data-action="mark-notification"]').first().click();
    await expect(page.locator('#stage [data-action="mark-notification"]')).toHaveCount(0);

    await page.locator('[data-action="delete-notification"]').first().click();
    await expect(page.locator('#stage')).toContainText('Nenhuma notificação');
  } finally {
    await context.close();
  }
});

test('E2E-14 admin envia Toc-Toc para usuário online', async ({ browser, request }) => {
  const admin = await createUser(request, 'admin_user');
  const target = await createUser(request, 'toc_target');
  promoteToAdmin(admin.id);

  const { context: contextAdmin, page: pageAdmin } = await newLoggedPage(browser, admin);
  const { context: contextTarget, page: pageTarget } = await newLoggedPage(browser, target);

  try {
    await pageAdmin.click('[data-nav="admin"]');
    await pageAdmin.fill('#admin-search', target.username);
    const tocButton = pageAdmin.locator('[data-action="admin-toc-toc"]').first();
    await expect(tocButton).toBeEnabled();
    await tocButton.click();

    await expect(pageTarget.locator('#toc-toc-layer')).toContainText('Toc-Toc!');
    await expect(pageTarget.locator('#toc-toc-layer')).toContainText(admin.username);
    await pageTarget.click('[data-action="dismiss-toc-toc"]');
    await expect(pageTarget.locator('#toc-toc-layer')).toBeEmpty();
  } finally {
    await contextAdmin.close();
    await contextTarget.close();
  }
});

test('E2E-15 interface sem dados demonstrativos e sem erros de página', async ({ browser, request }) => {
  const user = await createUser(request, 'clean');
  const context = await browser.newContext();
  const page = await context.newPage();
  const pageErrors = [];
  page.on('pageerror', (error) => pageErrors.push(String(error)));

  try {
    await loginViaUi(page, user);
    await expect(page.locator('#sidebar')).toContainText('Nenhuma conversa ainda');

    const text = await page.locator('body').innerText();
    expect(text).not.toMatch(/\b(QA|mock|seed|fict[íi]cio|demonstrativo)\b/i);

    for (const nav of ['friends', 'groups', 'notifications', 'settings', 'dms']) {
      await page.click(`[data-nav="${nav}"]`);
      await page.waitForTimeout(150);
    }
    expect(pageErrors).toEqual([]);
  } finally {
    await context.close();
  }
});

test('E2E-16 layout mobile abre a conversa e volta para a lista', async ({ browser, request }) => {
  const alice = await createUser(request, 'mob_a');
  const bob = await createUser(request, 'mob_b');
  await makeFriends(request, alice, bob);
  const conversationId = await createConversation(request, alice, bob.id);

  const context = await browser.newContext({ viewport: { width: 390, height: 844 } });
  const page = await context.newPage();
  try {
    await loginViaUi(page, alice);
    await page.locator(`[data-action="select-dm"][data-id="${conversationId}"]`).click();
    await expect(page.locator('#chat-message-input')).toBeVisible();
    await expect(page.locator('#app-view')).toHaveClass(/mobile-chat/);
    await page.click('[data-action="back"]');
    await expect(page.locator('#app-view')).not.toHaveClass(/mobile-chat/);
    await expect(page.locator('#sidebar')).toBeVisible();
  } finally {
    await context.close();
  }
});

test('E2E-17 perfil: overlay, edição de informações e aparência', async ({ browser, request }) => {
  const user = await createUser(request, 'prof');
  const { context, page } = await newLoggedPage(browser, user);
  try {
    await page.click('#rail-me-avatar');
    const overlay = page.locator('#profile-overlay-root');
    await expect(overlay.locator('.profile-overlay-backdrop')).toBeVisible();
    await expect(overlay).toContainText(`@${user.username}`);

    await overlay.locator('[data-action="edit-profile"]').click();
    await expect(page.locator('#profile-display-name')).toBeVisible();
    await page.fill('#profile-display-name', 'Nome Editado');
    await page.fill('#profile-bio', 'Bio do teste E2E');
    await page.fill('#profile-custom-status', 'Disponível');
    await page.click('[data-modal-form="profile-info"] button[type="submit"]');
    await expect(page.locator('#profile-display-name')).toHaveValue('Nome Editado');

    await page.click('[data-profile-tab="appearance"]');
    await page.click('[data-action="profile-frame"][data-frame="dinosaur"]');
    await expect(page.locator('#rail-me-avatar')).toHaveClass(/frame-dinosaur/);
    await page.click('[data-action="profile-color"][data-color="#3498db"]');
    await expect.poll(() => page.evaluate(() => state.me.profile_color)).toBe('#3498db');

    await page.locator('#modal-close').click();
    await expect(overlay).toContainText('Nome Editado');
    await overlay.locator('[data-action="close-profile"]').first().click();
    await expect(overlay).toBeEmpty();
  } finally {
    await context.close();
  }
});

test('E2E-18 mensagens: responder, copiar e excluir', async ({ browser, request }) => {
  const alice = await createUser(request, 'msg_a');
  const bob = await createUser(request, 'msg_b');
  await makeFriends(request, alice, bob);
  const conversationId = await createConversation(request, alice, bob.id);

  const contextA = await browser.newContext({ permissions: ['clipboard-read', 'clipboard-write'] });
  const contextB = await browser.newContext();
  const pageA = await contextA.newPage();
  const pageB = await contextB.newPage();
  try {
    await loginViaUi(pageA, alice);
    await loginViaUi(pageB, bob);
    for (const page of [pageA, pageB]) {
      await page.locator(`[data-action="select-dm"][data-id="${conversationId}"]`).click();
      await expect(page.locator('#chat-message-input')).toBeVisible();
    }

    const original = `original-${Date.now()}`;
    await pageA.fill('#chat-message-input', original);
    await pageA.press('#chat-message-input', 'Enter');
    const rowB = pageB.locator('.msg-row', { hasText: original });
    await expect(rowB).toBeVisible();
    const messageId = await rowB.getAttribute('data-msg-id');

    // Copiar (captura o texto entregue à API de clipboard)
    await pageB.evaluate(() => {
      window.__copiedText = null;
      if (navigator.clipboard) {
        navigator.clipboard.writeText = async (text) => { window.__copiedText = text; };
      }
    });
    await rowB.click({ button: 'right' });
    await expect(pageB.locator('#context-menu')).toBeVisible();
    await pageB.locator('[data-menu="copy"]').click();
    expect(await pageB.evaluate(() => window.__copiedText)).toBe(original);

    // Responder
    await rowB.click({ button: 'right' });
    await pageB.locator('[data-menu="reply"]').click();
    await expect(pageB.locator('.reply-preview')).toContainText(original);
    await pageB.fill('#chat-message-input', 'resposta e2e');
    await pageB.press('#chat-message-input', 'Enter');
    const replyRowA = pageA.locator('.msg-row', { hasText: 'resposta e2e' });
    await expect(replyRowA.locator('.msg-reply-ref')).toContainText(original);

    // Excluir a mensagem original
    const rowA = pageA.locator(`#msg-${messageId}`);
    await rowA.click({ button: 'right' });
    await pageA.locator('[data-menu="delete"]').click();
    await pageA.locator('#confirm-ok').click();
    await expect(pageB.locator(`#msg-${messageId} .msg-deleted`)).toBeVisible();
    await expect(pageA.locator(`#msg-${messageId} .msg-deleted`)).toBeVisible();
  } finally {
    await contextA.close();
    await contextB.close();
  }
});

test('E2E-19 troca de senha encerra a sessão e permite novo login', async ({ browser, request }) => {
  const user = await createUser(request, 'pwd');
  const { context, page } = await newLoggedPage(browser, user);
  const newPassword = 'N3w!Pass-456';
  try {
    await page.click('[data-nav="settings"]');
    await page.click('[data-action="edit-profile-password"]');
    await page.fill('#profile-current-password', user.password);
    await page.fill('#profile-new-password', newPassword);
    await page.fill('#profile-confirm-password', newPassword);
    await page.click('[data-modal-form="profile-password"] button[type="submit"]');
    await expect(page.locator('#auth-view')).toBeVisible();

    await page.fill('#auth-identifier', user.email);
    await page.fill('#auth-password', newPassword);
    await page.click('#auth-submit');
    await expect(page.locator('#app-view')).toBeVisible();
  } finally {
    await context.close();
  }
});

test('E2E-20 convite de grupo é aceito pela interface', async ({ browser, request }) => {
  const owner = await createUser(request, 'inv_owner');
  const invitee = await createUser(request, 'inv_invitee');
  await makeFriends(request, owner, invitee);
  const groupResponse = await request.post(`${API}/groups/`, {
    headers: { Authorization: `Bearer ${owner.token}` },
    data: { name: 'Grupo Convite UI' },
  });
  const group = await groupResponse.json();
  const inviteResponse = await request.post(`${API}/groups/${group.id}/invitations`, {
    headers: { Authorization: `Bearer ${owner.token}` },
    data: { invitee_id: invitee.id },
  });
  expect(inviteResponse.status()).toBe(201);

  const { context, page } = await newLoggedPage(browser, invitee);
  try {
    await page.click('[data-nav="groups"]');
    await expect(page.locator('#sidebar [data-action="accept-invitation"]')).toHaveCount(1);
    await page.locator('[data-action="accept-invitation"]').first().click();
    await expect(page.locator('#sidebar')).toContainText('Grupo Convite UI');
    await expect(page.locator('#sidebar [data-action="accept-invitation"]')).toHaveCount(0);
  } finally {
    await context.close();
  }
});

test('E2E-21 sessão restaurada com access token inválido usa o refresh', async ({ browser, request }) => {
  const user = await createUser(request, 'refresh');
  const { context, page } = await newLoggedPage(browser, user);
  try {
    await page.evaluate(() => {
      const key = 'bip_session_tokens_v1';
      const parsed = JSON.parse(sessionStorage.getItem(key));
      parsed.accessToken = 'token-invalido-para-teste';
      sessionStorage.setItem(key, JSON.stringify(parsed));
    });
    await page.reload();
    await expect(page.locator('#app-view')).toBeVisible();
    const stored = await page.evaluate(() => JSON.parse(sessionStorage.getItem('bip_session_tokens_v1')));
    expect(stored.accessToken).not.toBe('token-invalido-para-teste');
    expect(stored.refreshToken).toBeTruthy();
  } finally {
    await context.close();
  }
});

test('E2E-22 paginação carrega mensagens mais antigas', async ({ browser, request }) => {
  const alice = await createUser(request, 'page_a');
  const bob = await createUser(request, 'page_b');
  await makeFriends(request, alice, bob);
  const conversationId = await createConversation(request, alice, bob.id);
  for (let index = 0; index < 45; index += 1) {
    const response = await request.post(`${API}/conversations/${conversationId}/messages`, {
      headers: { Authorization: `Bearer ${alice.token}` },
      data: { content: `msg-${index}` },
    });
    expect(response.status()).toBe(201);
  }

  const { context, page } = await newLoggedPage(browser, alice);
  try {
    await page.locator(`[data-action="select-dm"][data-id="${conversationId}"]`).click();
    await expect(page.locator('#messages-scroll-area')).toContainText('msg-44');
    const loadMore = page.locator('[data-action="load-more-messages"]');
    await expect(loadMore).toBeVisible();
    await loadMore.click();
    await expect(page.locator('#messages-scroll-area')).toContainText('msg-0');
    await expect(page.locator('[data-action="load-more-messages"]')).toHaveCount(0);
  } finally {
    await context.close();
  }
});

test('E2E-23 membro convidado acessa o canal e troca mensagens em tempo real', async ({ browser, request }) => {
  const owner = await createUser(request, 'rt_owner');
  const member = await createUser(request, 'rt_member');
  await makeFriends(request, owner, member);
  const ownerAuth = { headers: { Authorization: `Bearer ${owner.token}` } };

  const groupResponse = await request.post(`${API}/groups/`, { ...ownerAuth, data: { name: 'Grupo Tempo Real' } });
  expect(groupResponse.status()).toBe(201);
  const group = await groupResponse.json();

  const categoryResponse = await request.post(`${API}/groups/${group.id}/categories`, { ...ownerAuth, data: { name: 'Tempo Real' } });
  expect(categoryResponse.status()).toBe(201);
  const category = await categoryResponse.json();

  const channelResponse = await request.post(`${API}/groups/${group.id}/channels`, {
    ...ownerAuth,
    data: { name: 'tempo-real', category_id: category.id },
  });
  expect(channelResponse.status()).toBe(201);
  const channel = await channelResponse.json();

  const previous = await request.post(`${API}/conversations/${channel.conversation_id}/messages`, {
    ...ownerAuth,
    data: { content: 'mensagem anterior ao membro' },
  });
  expect(previous.status()).toBe(201);

  const inviteResponse = await request.post(`${API}/groups/${group.id}/invitations`, {
    ...ownerAuth,
    data: { invitee_id: member.id },
  });
  expect(inviteResponse.status()).toBe(201);
  const invitation = await inviteResponse.json();
  const acceptResponse = await request.post(`${API}/groups/invitations/${invitation.id}/respond`, {
    headers: { Authorization: `Bearer ${member.token}` },
    data: { accept: true },
  });
  expect(acceptResponse.status()).toBe(200);

  const contextOwner = await browser.newContext();
  const contextMember = await browser.newContext();
  const pageOwner = await contextOwner.newPage();
  const pageMember = await contextMember.newPage();
  try {
    await loginViaUi(pageOwner, owner);
    await loginViaUi(pageMember, member);

    for (const page of [pageOwner, pageMember]) {
      await page.click('[data-nav="groups"]');
      await page.locator(`[data-action="open-group"][data-id="${group.id}"]`).first().click();
      await page.locator('[data-action="open-channel"]', { hasText: 'tempo-real' }).click();
      await expect(page.locator('#channel-message-input')).toBeVisible();
      await expect(page.locator('#messages-scroll-area')).toContainText('mensagem anterior ao membro');
    }

    const ownerText = `owner-${Date.now()}`;
    await pageOwner.fill('#channel-message-input', ownerText);
    await pageOwner.press('#channel-message-input', 'Enter');
    await expect(pageMember.locator('#messages-scroll-area')).toContainText(ownerText);

    const memberText = `member-${Date.now()}`;
    await pageMember.fill('#channel-message-input', memberText);
    await pageMember.press('#channel-message-input', 'Enter');
    await expect(pageOwner.locator('#messages-scroll-area')).toContainText(memberText);

    // Alinhamento no canal do grupo: próprias à direita, recebidas à esquerda.
    const ownBox = await pageOwner.locator('.msg-row.own .msg-bubble').last().boundingBox();
    const otherBox = await pageOwner.locator('.msg-row:not(.own) .msg-bubble').last().boundingBox();
    expect(ownBox.x).toBeGreaterThan(otherBox.x);
  } finally {
    await contextOwner.close();
    await contextMember.close();
  }
});

test('E2E-24 UI de mensagens: alinhamento, foco, menu de contexto e botão de imagem', async ({ browser, request }) => {
  const alice = await createUser(request, 'ui_a');
  const bob = await createUser(request, 'ui_b');
  await makeFriends(request, alice, bob);
  const conversationId = await createConversation(request, alice, bob.id);

  const contextA = await browser.newContext();
  const contextB = await browser.newContext();
  const pageA = await contextA.newPage();
  const pageB = await contextB.newPage();
  try {
    await loginViaUi(pageA, alice);
    await loginViaUi(pageB, bob);
    for (const page of [pageA, pageB]) {
      await page.locator(`[data-action="select-dm"][data-id="${conversationId}"]`).click();
      await expect(page.locator('#chat-message-input')).toBeVisible();
    }

    await pageA.fill('#chat-message-input', 'minha mensagem');
    await pageA.press('#chat-message-input', 'Enter');
    await pageB.fill('#chat-message-input', 'mensagem recebida');
    await pageB.press('#chat-message-input', 'Enter');
    await expect(pageA.locator('#messages-scroll-area')).toContainText('mensagem recebida');

    // Alinhamento no DM: própria à direita, recebida à esquerda.
    const ownBox = await pageA.locator('.msg-row.own .msg-bubble').last().boundingBox();
    const otherBox = await pageA.locator('.msg-row:not(.own) .msg-bubble').last().boundingBox();
    expect(ownBox.x).toBeGreaterThan(otherBox.x);

    // Foco do composer: textarea sem outline; container com indicador discreto.
    await pageA.locator('#chat-message-input').click();
    await pageA.waitForTimeout(250);
    const focused = await pageA.evaluate(() => {
      const textarea = document.getElementById('chat-message-input');
      const box = textarea.closest('.composer-box');
      return {
        outlineStyle: getComputedStyle(textarea).outlineStyle,
        outlineWidth: getComputedStyle(textarea).outlineWidth,
        boxShadow: getComputedStyle(box).boxShadow,
      };
    });
    expect(focused.outlineWidth).toBe('0px');
    expect(focused.boxShadow).not.toBe('none');

    await pageA.evaluate(() => document.getElementById('chat-message-input').blur());
    await pageA.waitForTimeout(250);
    expect(await pageA.evaluate(() => getComputedStyle(document.querySelector('.composer-box')).boxShadow)).toBe('none');

    // Botão de imagem: apenas visual, sem seletor de arquivo.
    let chooserOpened = false;
    pageA.on('filechooser', () => { chooserOpened = true; });
    const mediaButton = pageA.locator('#btn-media-placeholder');
    await expect(mediaButton).toBeVisible();
    await expect(mediaButton).toHaveAttribute('title', 'Enviar imagem (em breve)');
    await mediaButton.click();
    await pageA.waitForTimeout(300);
    expect(chooserOpened).toBe(false);

    // Menu de contexto: opções, limites da tela, Esc e clique fora.
    const menu = pageA.locator('#context-menu');
    const row = pageA.locator('.msg-row.own').last();
    const rowBox = await row.boundingBox();
    await row.click({ button: 'right', position: { x: rowBox.width - 4, y: rowBox.height - 4 } });
    await expect(menu).toBeVisible();
    await expect(menu).toContainText('Responder');
    await expect(menu).toContainText('Copiar mensagem');
    await expect(menu).toContainText('Ver perfil do autor');

    const menuBox = await menu.boundingBox();
    const viewport = pageA.viewportSize();
    expect(menuBox.x).toBeGreaterThanOrEqual(0);
    expect(menuBox.y).toBeGreaterThanOrEqual(0);
    expect(menuBox.x + menuBox.width).toBeLessThanOrEqual(viewport.width + 1);
    expect(menuBox.y + menuBox.height).toBeLessThanOrEqual(viewport.height + 1);

    await pageA.keyboard.press('Escape');
    await expect(menu).toBeHidden();

    await row.click({ button: 'right' });
    await expect(menu).toBeVisible();
    await pageA.locator('#sidebar .sidebar-title').click();
    await expect(menu).toBeHidden();

    // Clique normal não abre o menu.
    await row.click({ position: { x: 5, y: 5 } });
    await expect(menu).toBeHidden();

    // Ver perfil do autor pelo menu.
    await row.click({ button: 'right' });
    await pageA.locator('[data-menu="profile"]').click();
    await expect(pageA.locator('#profile-overlay-root .profile-overlay-backdrop')).toBeVisible();
    await pageA.locator('#profile-overlay-root [data-action="close-profile"]').first().click();
    await expect(pageA.locator('#profile-overlay-root')).toBeEmpty();

    // Mobile: composer e menu continuam dentro da tela.
    await pageA.setViewportSize({ width: 390, height: 844 });
    await pageA.locator('#chat-message-input').click();
    await pageA.locator('.msg-row.own').last().click({ button: 'right', position: { x: 120, y: 12 } });
    await expect(menu).toBeVisible();
    const mobileBox = await menu.boundingBox();
    expect(mobileBox.x + mobileBox.width).toBeLessThanOrEqual(391);
    expect(mobileBox.y + mobileBox.height).toBeLessThanOrEqual(845);
    await pageA.keyboard.press('Escape');
    await expect(menu).toBeHidden();

    // Toque longo (mobile) abre o mesmo menu.
    const touchRow = pageA.locator('.msg-row.own').last();
    const touchBox = await touchRow.boundingBox();
    await touchRow.dispatchEvent('pointerdown', { pointerType: 'touch', clientX: touchBox.x + 40, clientY: touchBox.y + 20 });
    await pageA.waitForTimeout(650);
    await expect(menu).toBeVisible();
    await touchRow.dispatchEvent('pointerup', { pointerType: 'touch', clientX: touchBox.x + 40, clientY: touchBox.y + 20 });
    await pageA.keyboard.press('Escape');
    await expect(menu).toBeHidden();
  } finally {
    await contextA.close();
    await contextB.close();
  }
});
