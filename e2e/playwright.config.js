// Configuração dos testes E2E do Bip Chat (Playwright + Chromium).
// Backend isolado em SQLite próprio na porta 8100; frontend em 8080.

const { defineConfig, devices } = require('@playwright/test');
const fs = require('node:fs');
const path = require('node:path');

const ROOT = path.resolve(__dirname, '..');
const TMP = path.join(__dirname, '.tmp');
// Banco novo por execução: evita apagar um SQLite em uso por recarga de config.
const DB = path.join(TMP, `e2e-${process.pid}-${Date.now()}.db`);
const API = 'http://127.0.0.1:8100';
const WEB = 'http://127.0.0.1:8080';

// Mantém apenas os bancos mais recentes do diretório de teste.
fs.mkdirSync(TMP, { recursive: true });
fs.readdirSync(TMP)
  .filter((name) => name.endsWith('.db'))
  .map((name) => path.join(TMP, name))
  .sort((a, b) => fs.statSync(a).mtimeMs - fs.statSync(b).mtimeMs)
  .slice(0, -10)
  .forEach((old) => fs.rmSync(old, { force: true }));

module.exports = defineConfig({
  testDir: './tests',
  timeout: 60_000,
  expect: { timeout: 15_000 },
  fullyParallel: false,
  workers: 1,
  retries: 0,
  reporter: [['list'], ['html', { open: 'never' }]],
  use: {
    baseURL: WEB,
    trace: 'retain-on-failure',
    screenshot: 'only-on-failure',
    video: 'off',
  },
  projects: [{ name: 'chromium', use: { ...devices['Desktop Chrome'] } }],
  webServer: [
    {
      command:
        `cd "${ROOT}" && ` +
        `DATABASE_URL='sqlite+aiosqlite:///${DB}' ` +
        `SECRET_KEY='e2e-secret-key-0123456789-0123456789' ` +
        `ALLOWED_ORIGINS='${WEB}' ` +
        `RATE_LIMIT_LOGIN=1000 RATE_LIMIT_REGISTER=1000 RATE_LIMIT_REFRESH=1000 ` +
        `.venv/bin/uvicorn app.main:socket_app --host 127.0.0.1 --port 8100`,
      url: `${API}/health`,
      reuseExistingServer: false,
      timeout: 120_000,
    },
    {
      command: `cd "${ROOT}" && .venv/bin/python serve_frontend.py`,
      url: `${WEB}/`,
      reuseExistingServer: true,
      timeout: 60_000,
    },
  ],
});
