// E2E-03: notificação privada chega somente ao destinatário.

const { test, expect } = require('@playwright/test');
const { API, createUser, loginViaUi, watch } = require('../support/app');

test('E2E-03 notificação privada chega só ao destinatário', async ({ browser, request }) => {
  const sender = await createUser(request, 'notif_from');
  const recipient = await createUser(request, 'notif_to');

  const contextSender = await browser.newContext();
  const contextRecipient = await browser.newContext();
  const pageSender = await contextSender.newPage();
  const pageRecipient = await contextRecipient.newPage();
  const observedSender = watch(pageSender);
  const observedRecipient = watch(pageRecipient);

  try {
    await loginViaUi(pageSender, sender);
    await loginViaUi(pageRecipient, recipient);

    // O WS de notificações entrega o contador inicial.
    await expect
      .poll(() => observedRecipient.wsFrames.some((frame) => frame.includes('unread_count')))
      .toBe(true);

    // Evento privado gerado para o destinatário.
    const response = await request.post(`${API}/friendships/request`, {
      headers: { Authorization: `Bearer ${sender.token}` },
      data: { addressee_id: recipient.id },
    });
    expect(response.status()).toBe(201);

    // O destinatário recebe o evento (Socket.IO); o remetente não.
    await expect
      .poll(() =>
        observedRecipient.wsFrames.some((frame) => frame.includes('friend_request_received'))
      )
      .toBe(true);
    expect(
      observedSender.wsFrames.some((frame) => frame.includes('friend_request_received'))
    ).toBe(false);
  } finally {
    await contextSender.close();
    await contextRecipient.close();
  }
});
