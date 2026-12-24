// E2E-01, E2E-06 e E2E-07: login, ticket, autenticação inválida e credenciais.

const { test, expect } = require('@playwright/test');
const {
  API,
  createUser,
  loginViaUi,
  watch,
  waitTicket,
} = require('../support/app');

test('E2E-01 login e emissão de ticket', async ({ page, request }) => {
  const user = await createUser(request, 'login');
  const observed = watch(page);
  const ticketPromise = waitTicket(page);

  await loginViaUi(page, user);

  const response = await ticketPromise;
  expect(response.status()).toBe(200);
  const payload = await response.json();
  expect(typeof payload.ticket).toBe('string');
  expect(payload.ticket.length).toBeGreaterThan(20);
  expect(payload.expires_in).toBe(30);

  await expect.poll(() => observed.wsUrls.length).toBeGreaterThan(0);
  for (const url of observed.wsUrls) {
    expect(url).not.toContain('token=');
    expect(url).not.toContain('ticket=');
    expect(url).not.toContain(payload.ticket);
  }
});

test('E2E-06 autenticação inválida é rejeitada', async ({ page, request }) => {
  const user = await createUser(request, 'invalid');
  await loginViaUi(page, user);

  const connect = (url, protocols) =>
    page.evaluate(
      ({ url, protocols }) =>
        new Promise((resolve) => {
          const socket = protocols
            ? new WebSocket(url, protocols)
            : new WebSocket(url);
          let opened = false;
          const timer = setTimeout(() => resolve(opened ? 'open' : 'timeout'), 8000);
          socket.onopen = () => {
            opened = true;
          };
          socket.onclose = (event) => {
            clearTimeout(timer);
            resolve(`closed:${event.code}:opened=${opened}`);
          };
        }),
      { url, protocols }
    );

  const base = 'ws://127.0.0.1:8100';

  // Ticket inexistente.
  expect(await connect(`${base}/ws/notifications`, ['bip-ticket.invalido'])).not.toBe('open');
  // JWT válido na query string não é mais aceito.
  expect(await connect(`${base}/ws/notifications?token=${user.token}`)).not.toBe('open');

  // Ticket consumido não pode ser reutilizado.
  const response = await request.post(`${API}/ws/tickets`, {
    headers: { Authorization: `Bearer ${user.token}` },
  });
  const { ticket } = await response.json();
  expect(await connect(`${base}/ws/notifications`, ['bip-v1', `bip-ticket.${ticket}`])).toBe('open');
  expect(await connect(`${base}/ws/notifications`, ['bip-v1', `bip-ticket.${ticket}`])).not.toBe('open');

  // Compatibilidade: apenas ?ticket= continua funcionando.
  const queryTicket = await request.post(`${API}/ws/tickets`, {
    headers: { Authorization: `Bearer ${user.token}` },
  });
  const { ticket: secondTicket } = await queryTicket.json();
  expect(await connect(`${base}/ws/notifications?ticket=${secondTicket}`)).toBe('open');
  expect(await connect(`${base}/ws/notifications?ticket=${secondTicket}`)).not.toBe('open');
});

test('E2E-08 tela inicial oferece e-mail e Google com botões equivalentes', async ({ page }) => {
  await page.goto('/?api=http%3A%2F%2F127.0.0.1%3A8100');

  await expect(page.getByRole('heading', { name: 'Bem-vindo ao Bip!' })).toBeVisible();
  const emailButton = page.locator('#auth-email-choice-btn');
  const googleButton = page.locator('#auth-google-btn');
  await expect(emailButton).toHaveText('Continuar com e-mail');
  await expect(googleButton).toHaveText('Continuar com Google');

  const emailBox = await emailButton.boundingBox();
  const googleBox = await googleButton.boundingBox();
  expect(Math.round(emailBox.width)).toBe(Math.round(googleBox.width));
  expect(Math.round(emailBox.height)).toBe(Math.round(googleBox.height));
  expect(googleBox.y).toBeGreaterThan(emailBox.y + emailBox.height - 1);

  const bodyText = await page.locator('#app').innerText();
  expect(bodyText).not.toMatch(/(^|\n)\s*OU\s*($|\n)/);

  await emailButton.click();
  await expect(page.locator('#auth-email')).toBeVisible();
  await page.getByRole('button', { name: 'Voltar' }).click();
  await expect(googleButton).toBeVisible();
});

test('E2E-09 retorno OAuth com erro usa mensagem segura e limpa a URL', async ({ page }) => {
  const payload = encodeURIComponent('<img src=x onerror=alert(1)>');
  await page.goto(
    `/?api=http%3A%2F%2F127.0.0.1%3A8100&oauth_error=${payload}&manter=1`
  );

  await expect(page.getByRole('heading', { name: 'Bem-vindo ao Bip!' })).toBeVisible();
  await expect(page.locator('#auth-error-box')).toHaveText(
    'Não foi possível entrar com Google. Tente novamente.'
  );
  expect(await page.locator('#auth-error-box img').count()).toBe(0);
  expect(page.url()).not.toContain('oauth_error');
  expect(page.url()).toContain('manter=1');
});

test('E2E-07 credenciais não aparecem nas URLs nem no console', async ({ page, request }) => {
  const user = await createUser(request, 'creds');
  const observed = watch(page);
  const ticketPromise = waitTicket(page);

  await loginViaUi(page, user);
  const payload = await (await ticketPromise).json();
  await page.waitForTimeout(1500);

  expect(observed.wsUrls.length).toBeGreaterThan(0);
  for (const url of observed.wsUrls) {
    expect(url).not.toContain('token=');
    expect(url).not.toContain('ticket=');
    expect(url).not.toContain(payload.ticket);
    expect(url).not.toContain(user.token);
  }
  for (const text of observed.consoleErrors) {
    expect(text).not.toContain(payload.ticket);
    expect(text).not.toContain(user.token);
  }
});
