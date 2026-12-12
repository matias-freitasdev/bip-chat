// E2E-02: WebSocket de conversa, envio e recebimento entre dois usuários.

const { test, expect } = require('@playwright/test');
const {
  createUser,
  makeFriends,
  createConversation,
  loginViaUi,
  watch,
} = require('../support/app');

test('E2E-02 WebSocket de conversa e troca de mensagens', async ({ browser, request }) => {
  const alice = await createUser(request, 'alice');
  const bob = await createUser(request, 'bob');
  await makeFriends(request, alice, bob);
  const conversationId = await createConversation(request, alice, bob.id);

  const contextA = await browser.newContext();
  const contextB = await browser.newContext();
  const pageA = await contextA.newPage();
  const pageB = await contextB.newPage();
  const observedA = watch(pageA);
  const observedB = watch(pageB);

  try {
    await loginViaUi(pageA, alice);
    await loginViaUi(pageB, bob);

    await pageA.locator(`button[onclick="Actions.selectConversation(${conversationId})"]`).click();
    await pageB.locator(`button[onclick="Actions.selectConversation(${conversationId})"]`).click();
    await expect(pageA.locator('#chat-message-input')).toBeVisible();
    await expect(pageB.locator('#chat-message-input')).toBeVisible();

    await expect.poll(() => observedA.wsUrls.length).toBeGreaterThan(0);
    await expect.poll(() => observedB.wsUrls.length).toBeGreaterThan(0);

    const text = `mensagem e2e ${Date.now()}`;
    await pageA.fill('#chat-message-input', text);
    await pageA.press('#chat-message-input', 'Enter');

    // O destinatário recebe em tempo real pelo WebSocket.
    await expect(
      pageB.locator('#messages-scroll-area').getByText(text, { exact: false })
    ).toBeVisible();

    // Nenhuma URL de WebSocket carrega JWT ou ticket.
    for (const observed of [observedA, observedB]) {
      for (const url of observed.wsUrls) {
        expect(url).not.toContain('token=');
        expect(url).not.toContain('ticket=');
      }
    }
  } finally {
    await contextA.close();
    await contextB.close();
  }
});
