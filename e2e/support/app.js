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
  await expect(page.locator('#auth-view')).toBeVisible();
}

async function chooseEmailLogin(page) {
  await expect(page.locator('#auth-identifier')).toBeVisible();
}

async function loginViaUi(page, user) {
  await openApp(page);
  await chooseEmailLogin(page);
  await page.fill('#auth-identifier', user.email);
  await page.fill('#auth-password', user.password);
  await page.click('#auth-submit');
  await expect(page.locator('#app-view')).toBeVisible();
  await expect(page.locator('#btn-logout')).toBeVisible();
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

function latestDbPath() {
  const fs = require('node:fs');
  const path = require('node:path');
  const dir = path.join(__dirname, '..', '.tmp');
  const files = fs
    .readdirSync(dir)
    .filter((name) => name.endsWith('.db'))
    .map((name) => path.join(dir, name))
    .sort((a, b) => fs.statSync(b).mtimeMs - fs.statSync(a).mtimeMs);
  return files[0] || null;
}

function promoteToAdmin(userId) {
  const { DatabaseSync } = require('node:sqlite');
  const dbPath = latestDbPath();
  if (!dbPath) throw new Error('Banco E2E não encontrado');
  const db = new DatabaseSync(dbPath);
  try {
    db.prepare('UPDATE users SET is_admin = 1 WHERE id = ?').run(userId);
  } finally {
    db.close();
  }
}

module.exports = {
  API,
  WEB,
  unique,
  createUser,
  makeFriends,
  createConversation,
  openApp,
  chooseEmailLogin,
  loginViaUi,
  watch,
  waitTicket,
  promoteToAdmin,
};
