// Helpers compartilhados dos testes E2E.

const { expect } = require('@playwright/test');

const API = 'http://127.0.0.1:8100';
const WEB = 'http://127.0.0.1:8080';

const unique = (prefix) =>
  `${prefix}_${Date.now().toString(36)}_${Math.random().toString(16).slice(2, 8)}`;

async function createUser(request, prefix = 'e2e') {
  const username = unique(prefix);
  const email = `${username}@bipchat.dev`;
  const password = 'Str0ng!Pass-123';

  const register = await request.post(`${API}/users/register`, {
    data: { username, email, password },
  });
  expect(register.status()).toBe(201);
  const created = await register.json();

  const login = await request.post(`${API}/users/login`, {
    form: { username: email, password },
  });
  expect(login.status()).toBe(200);
  const session = await login.json();

  return { id: created.id, username, email, password, token: session.access_token };
}

async function makeFriends(request, first, second) {
  const request1 = await request.post(`${API}/friendships/request`, {
    headers: { Authorization: `Bearer ${first.token}` },
    data: { addressee_id: second.id },
  });
  expect(request1.status()).toBe(201);
  const friendship = await request1.json();

  const accept = await request.post(`${API}/friendships/${friendship.id}/accept`, {
    headers: { Authorization: `Bearer ${second.token}` },
  });
  expect(accept.status()).toBe(200);
  return friendship.id;
}

async function createConversation(request, owner, otherId) {
  const response = await request.post(`${API}/conversations/`, {
    headers: { Authorization: `Bearer ${owner.token}` },
    data: { recipient_id: otherId },
  });
  expect(response.status()).toBe(201);
  return (await response.json()).id;
}

async function openApp(page) {
  await page.goto(`/?api=${encodeURIComponent(API)}`);
}

async function chooseEmailLogin(page) {
  await page.click('#auth-email-choice-btn');
  await expect(page.locator('#auth-email')).toBeVisible();
}

async function loginViaUi(page, user) {
  await openApp(page);
  await chooseEmailLogin(page);
  await page.fill('#auth-email', user.email);
  await page.fill('#auth-password', user.password);
  await page.click('#auth-submit-btn');
  await expect(page.locator('button[title="Sair da conta"]')).toBeVisible();
}

function watch(page) {
  const wsUrls = [];
  const wsFrames = [];
  const closed = [];
  const consoleErrors = [];

  page.on('websocket', (ws) => {
    wsUrls.push(ws.url());
    ws.on('framereceived', (frame) => wsFrames.push(String(frame.payload)));
    ws.on('close', () => closed.push(ws.url()));
  });
  page.on('console', (msg) => {
    if (msg.type() === 'error') consoleErrors.push(msg.text());
  });

  return { wsUrls, wsFrames, closed, consoleErrors };
}

function waitTicket(page) {
  return page.waitForResponse(
    (response) =>
      response.url().includes('/ws/tickets') &&
      response.request().method() === 'POST'
  );
}

module.exports = {
  API,
  WEB,
  createUser,
  makeFriends,
  createConversation,
  openApp,
  chooseEmailLogin,
  loginViaUi,
  watch,
  waitTicket,
};
