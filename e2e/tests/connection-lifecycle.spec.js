// E2E-04 (reconexão automática) e E2E-05 (logout).

const { test, expect } = require('@playwright/test');
const { createUser, loginViaUi, watch } = require('../support/app');

const trackTickets = (page) => {
  const tickets = [];
  page.on('response', (response) => {
    if (response.url().includes('/ws/tickets') && response.request().method() === 'POST') {
      tickets.push(response);
    }
  });
  return tickets;
};

test('E2E-04 reconexão automática solicita um novo ticket', async ({ page, request }) => {
  const user = await createUser(request, 'reconn');
  const observed = watch(page);
  const tickets = trackTickets(page);

  // Intercepta o WebSocket de notificações e derruba a primeira conexão de
  // forma controlada; as seguintes passam normalmente.
  let connections = 0;
  let dropped = false;
  await page.routeWebSocket(/\/ws\/notifications/, (ws) => {
    connections += 1;
    const server = ws.connectToServer();
    if (!dropped) {
      dropped = true;
      setTimeout(() => {
        try {
          server.close();
        } catch (_) {
          // já fechado
        }
      }, 500);
    }
  });

  await loginViaUi(page, user);
  await expect.poll(() => observed.wsUrls.length).toBeGreaterThan(0);
  await expect.poll(() => tickets.length).toBeGreaterThan(0);
  const ticketsBefore = tickets.length;

  // Após a queda, o app reconecta e pede novo ticket.
  await expect.poll(() => connections, { timeout: 40_000 }).toBeGreaterThan(1);
  await expect.poll(() => tickets.length, { timeout: 40_000 }).toBeGreaterThan(ticketsBefore);
});

test('E2E-05 logout encerra conexões e não reconecta', async ({ page, request }) => {
  const user = await createUser(request, 'logout');
  const observed = watch(page);
  const tickets = trackTickets(page);

  await loginViaUi(page, user);
  await expect.poll(() => observed.wsUrls.length).toBeGreaterThan(0);
  const closedBefore = observed.closed.length;

  await page.click('button[title="Sair da conta"]');
  await expect(page.locator('#auth-email-choice-btn')).toBeVisible();
  await page.click('#auth-email-choice-btn');
  await expect(page.locator('#auth-email')).toBeVisible();

  // As conexões abertas são encerradas.
  await expect.poll(() => observed.closed.length, { timeout: 15_000 }).toBeGreaterThan(closedBefore);

  // Nenhuma nova conexão/ticket depois do logout.
  const ticketsAfterLogout = tickets.length;
  const urlsAfterLogout = observed.wsUrls.length;
  await page.waitForTimeout(3000);
  expect(tickets.length).toBe(ticketsAfterLogout);
  expect(observed.wsUrls.length).toBe(urlsAfterLogout);

  // Sessão não continua acessível pelo frontend.
  await page.reload();
  await expect(page.locator('#auth-email-choice-btn')).toBeVisible();
  await page.click('#auth-email-choice-btn');
  await expect(page.locator('#auth-email')).toBeVisible();
});
