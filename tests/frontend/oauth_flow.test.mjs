// Testes do fluxo OAuth no frontend (window.BipOAuthFlow e tela de escolha).
// Executar com:
//   node --test tests/frontend/oauth_flow.test.mjs

import test from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { fileURLToPath } from 'node:url';
import { dirname, join } from 'node:path';
import vm from 'node:vm';

const here = dirname(fileURLToPath(import.meta.url));
const html = readFileSync(join(here, '..', '..', 'veja.html'), 'utf8');

const START = '// ==== BIP_OAUTH_FLOW_START ====';
const END = '// ==== BIP_OAUTH_FLOW_END ====';
const start = html.indexOf(START);
const end = html.indexOf(END);
assert.ok(start >= 0 && end > start, 'bloco BIP_OAUTH_FLOW não encontrado em veja.html');

const context = vm.createContext({ window: {}, URL, URLSearchParams });
vm.runInContext(html.slice(start, end), context, {
  filename: 'veja.html#BipOAuthFlow',
});
const { parseCallback, consumeCallbackUrl, errorMessage, startUrl } =
  context.window.BipOAuthFlow;

function fakeLocation(search, pathname = '/', hash = '') {
  return { search, pathname, hash };
}

function fakeHistory() {
  const calls = [];
  return {
    calls,
    replaceState(state, title, url) {
      calls.push(url);
    },
  };
}

const plain = (value) => ({ ...value });

test('1. parseCallback extrai oauth_code e oauth_error', () => {
  assert.deepEqual(
    plain(parseCallback('?oauth_code=abc_123&api=http%3A%2F%2F127.0.0.1%3A8100')),
    { code: 'abc_123', error: '' }
  );
  assert.deepEqual(plain(parseCallback('?oauth_error=account_exists')), {
    code: '',
    error: 'account_exists',
  });
  assert.deepEqual(plain(parseCallback('?api=http://x')), { code: '', error: '' });
  assert.deepEqual(plain(parseCallback('')), { code: '', error: '' });
});

test('2. oauth_code gigante ou em branco não é aceito', () => {
  assert.equal(parseCallback(`?oauth_code=${'a'.repeat(513)}`).code, '');
  assert.equal(parseCallback('?oauth_code=%20%20').code, '');
});

test('3. consumeCallbackUrl limpa parâmetros sensíveis preservando o restante', () => {
  const history = fakeHistory();
  const result = consumeCallbackUrl(
    fakeLocation('?api=http%3A%2F%2F127.0.0.1%3A8100&oauth_code=handoff123&x=1', '/veja.html', '#topo'),
    history
  );
  assert.deepEqual(plain(result), { code: 'handoff123', error: '' });
  assert.deepEqual(history.calls, ['/veja.html?api=http%3A%2F%2F127.0.0.1%3A8100&x=1#topo']);
  assert.equal(history.calls[0].includes('handoff123'), false);
});

test('4. consumeCallbackUrl limpa erro e também código inválido da URL', () => {
  const errorHistory = fakeHistory();
  const errorResult = consumeCallbackUrl(
    fakeLocation('?oauth_error=account_exists&api=http%3A%2F%2Fapi'),
    errorHistory
  );
  assert.deepEqual(plain(errorResult), { code: '', error: 'account_exists' });
  assert.deepEqual(errorHistory.calls, ['/?api=http%3A%2F%2Fapi']);

  const invalidHistory = fakeHistory();
  const invalidResult = consumeCallbackUrl(
    fakeLocation(`?oauth_code=${'a'.repeat(600)}&api=http%3A%2F%2Fapi`),
    invalidHistory
  );
  assert.deepEqual(plain(invalidResult), { code: '', error: '' });
  assert.deepEqual(invalidHistory.calls, ['/?api=http%3A%2F%2Fapi']);

  const cleanHistory = fakeHistory();
  consumeCallbackUrl(fakeLocation('?api=http%3A%2F%2Fapi'), cleanHistory);
  assert.deepEqual(cleanHistory.calls, []);
});

test('5. errorMessage usa apenas mensagens da whitelist', () => {
  const GENERIC = 'Não foi possível entrar com Google. Tente novamente.';
  assert.match(errorMessage('account_exists'), /Já existe uma conta/);
  assert.match(errorMessage('cancelled'), /cancelado/);
  const payload = '<img src=x onerror=alert(1)>';
  assert.equal(errorMessage(payload).includes('<img'), false);
  assert.equal(errorMessage(payload), GENERIC);
  assert.equal(errorMessage(undefined), GENERIC);
  for (const inherited of [
    'toString',
    'constructor',
    '__proto__',
    'hasOwnProperty',
    'valueOf',
    'prototype',
  ]) {
    assert.equal(errorMessage(inherited), GENERIC, inherited);
  }
});

test('6. startUrl aponta para o backend e remove barra duplicada', () => {
  assert.equal(
    startUrl('https://bip-chat.onrender.com/'),
    'https://bip-chat.onrender.com/auth/google/start'
  );
  assert.equal(
    startUrl('http://127.0.0.1:8100'),
    'http://127.0.0.1:8100/auth/google/start'
  );
  assert.equal(
    startUrl('https://bip-chat.onrender.com/base/'),
    'https://bip-chat.onrender.com/base/auth/google/start'
  );
});

test('6b. startUrl rejeita esquemas perigosos e URLs inválidas', () => {
  for (const value of [
    'javascript:alert(1)',
    'JaVaScRiPt:alert(1)',
    'data:text/html,<script>alert(1)</script>',
    'vbscript:msgbox(1)',
    'ftp://example.com',
    'file:///etc/passwd',
    '//evil.example.com',
    'https://user:pass@example.com',
    'https://example.com/?next=1',
    'https://example.com/#x',
    'https://exa mple.com',
    'https://example.com\n@evil.example',
    '',
    '   ',
    'https://',
    'not-a-url',
  ]) {
    assert.equal(startUrl(value), '', JSON.stringify(value));
  }
});

test('7. tela inicial oferece login por e-mail/usuário, cadastro e Google', () => {
  const authStart = html.indexOf('function renderAuth(state) {');
  const authEnd = html.indexOf('async function startGoogleLogin() {', authStart);
  assert.ok(authStart >= 0 && authEnd > authStart, 'renderAuth não encontrado');
  const authSection = html.slice(authStart, authEnd);

  assert.ok(authSection.includes('authMode'));
  assert.ok(authSection.includes('authBusy'));
  assert.ok(authSection.includes('oauthProcessing'));

  assert.ok(html.includes('data-auth-tab="login"'));
  assert.ok(html.includes('data-auth-tab="register"'));
  assert.ok(html.includes('id="auth-identifier"'));
  assert.ok(html.includes('id="auth-password"'));
  assert.ok(html.includes('id="auth-submit"'));
  assert.ok(html.includes('id="auth-username"'));
  assert.ok(html.includes('id="auth-email"'));
  assert.ok(html.includes('id="btn-google-oauth"'));
  assert.ok(html.includes('Continuar com Google'));
  assert.equal(html.includes('__BIP_GOOGLE_AUTH_URL__'), false);
});

test('8. segredo do cliente Google nunca aparece no frontend', () => {
  assert.equal(html.includes('GOOGLE_CLIENT_SECRET'), false);
  assert.equal(/client_secret\s*[:=]/.test(html), false);
});

const API_START = '// ==== BIP_API_BASE_URL_START ====';
const API_END = '// ==== BIP_API_BASE_URL_END ====';
const apiStart = html.indexOf(API_START);
const apiEnd = html.indexOf(API_END);
assert.ok(apiStart >= 0 && apiEnd > apiStart, 'bloco BIP_API_BASE_URL não encontrado');
const apiBlock = html.slice(apiStart, apiEnd);

function resolveApiBase({
  search = '',
  hostname = 'app.example.com',
  stored = null,
  meta = null,
} = {}) {
  const storage = new Map();
  if (stored !== null) storage.set('bip_api_url', stored);
  const writes = [];
  const sandbox = {
    window: {
      location: { hostname, search },
      localStorage: {
        getItem(key) {
          return storage.has(key) ? storage.get(key) : null;
        },
        setItem(key, value) {
          writes.push([key, value]);
          storage.set(key, value);
        },
      },
      BIP_API_BASE_URL: undefined,
    },
    document: {
      querySelector(selector) {
        if (selector === 'meta[name="bip-api-url"]' && meta !== null) {
          return { content: meta };
        }
        return null;
      },
    },
    URL,
    URLSearchParams,
  };
  vm.runInContext(apiBlock, vm.createContext(sandbox), {
    filename: 'veja.html#BIP_API_BASE_URL',
  });
  return {
    url: sandbox.window.BIP_API_BASE_URL,
    writes,
    stored: storage.get('bip_api_url') ?? null,
  };
}

test('9. BIP_API_BASE_URL aceita ?api http/https válido e normaliza', () => {
  const valid = resolveApiBase({
    search: `?api=${encodeURIComponent('https://api.example.com/')}`,
  });
  assert.equal(valid.url, 'https://api.example.com');
  assert.deepEqual(valid.writes, [['bip_api_url', 'https://api.example.com']]);

  const local = resolveApiBase({
    hostname: '127.0.0.1',
    search: `?api=${encodeURIComponent('http://127.0.0.1:8100/')}`,
  });
  assert.equal(local.url, 'http://127.0.0.1:8100');
  assert.deepEqual(local.writes, [['bip_api_url', 'http://127.0.0.1:8100']]);
});

test('9b. BIP_API_BASE_URL rejeita ?api perigoso e não persiste', () => {
  const badValues = [
    'javascript:alert(1)',
    'data:text/html,<script>alert(1)</script>',
    'vbscript:msgbox(1)',
    'ftp://example.com',
    'https://user:pass@example.com',
    'https://exa mple.com',
    '//evil.example.com',
  ];
  for (const value of badValues) {
    const result = resolveApiBase({
      search: `?api=${encodeURIComponent(value)}`,
    });
    assert.equal(result.url, 'https://bip-chat.onrender.com', value);
    assert.deepEqual(result.writes, [], value);
    assert.equal(result.stored, null, value);
  }
  const local = resolveApiBase({
    hostname: 'localhost',
    search: `?api=${encodeURIComponent('javascript:alert(1)')}`,
  });
  assert.equal(local.url, 'http://127.0.0.1:8000');
  assert.deepEqual(local.writes, []);

  const preserved = resolveApiBase({
    search: `?api=${encodeURIComponent('javascript:alert(1)')}`,
    stored: 'https://stored.example/',
  });
  assert.equal(preserved.url, 'https://stored.example');
  assert.deepEqual(preserved.writes, []);
});

test('9c. BIP_API_BASE_URL valida localStorage e meta', () => {
  assert.equal(
    resolveApiBase({ stored: 'https://stored.example/' }).url,
    'https://stored.example'
  );
  assert.equal(
    resolveApiBase({ meta: 'http://127.0.0.1:8100/' }).url,
    'http://127.0.0.1:8100'
  );
  for (const value of [
    'javascript:alert(1)',
    'data:text/html,<script>alert(1)</script>',
    'vbscript:msgbox(1)',
    'ftp://example.com',
  ]) {
    assert.equal(
      resolveApiBase({ stored: value }).url,
      'https://bip-chat.onrender.com',
      `stored:${value}`
    );
    assert.equal(
      resolveApiBase({ meta: value }).url,
      'https://bip-chat.onrender.com',
      `meta:${value}`
    );
  }
});

const EARLY_START = '// ==== BIP_OAUTH_EARLY_CALLBACK_START ====';
const EARLY_END = '// ==== BIP_OAUTH_EARLY_CALLBACK_END ====';
const earlyStart = html.indexOf(EARLY_START);
const earlyEnd = html.indexOf(EARLY_END);
const firstExternalScript = html.indexOf('<script src=');
assert.ok(earlyStart >= 0 && earlyEnd > earlyStart, 'bloco OAuth antecipado não encontrado');
assert.ok(earlyEnd < html.indexOf('<body>'), 'captura OAuth deve ocorrer antes do body');
assert.ok(
  firstExternalScript === -1 || firstExternalScript > earlyEnd,
  'limpeza antecipada do OAuth deve ocorrer antes dos scripts externos'
);
const earlyBlock = html.slice(earlyStart, earlyEnd);

function runEarlyCallback({ search = '', pathname = '/', hash = '' } = {}) {
  const calls = [];
  const windowObject = {
    location: { search, pathname, hash },
    history: {
      replaceState(state, title, url) {
        calls.push(url);
      },
    },
  };
  const sandbox = { window: windowObject, URLSearchParams };
  const context = vm.createContext(sandbox);
  vm.runInContext(earlyBlock, context, {
    filename: 'veja.html#BIP_OAUTH_EARLY_CALLBACK',
  });
  const consume = vm.runInContext('takeInitialOAuthCallback', context);
  return {
    consume,
    windowObject,
    globalKeys: Object.getOwnPropertyNames(sandbox),
    calls,
  };
}

test('10. captura inicial remove oauth_code da URL sem expor handoff em window', () => {
  const result = runEarlyCallback({
    search: '?api=http%3A%2F%2F127.0.0.1%3A8100&oauth_code=handoff123&x=1',
    pathname: '/veja.html',
    hash: '#topo',
  });
  assert.deepEqual(plain(result.consume()), { code: 'handoff123', error: '' });
  assert.equal(result.consume(), null);
  assert.deepEqual(result.calls, [
    '/veja.html?api=http%3A%2F%2F127.0.0.1%3A8100&x=1#topo',
  ]);
  assert.equal(result.calls[0].includes('handoff123'), false);

  assert.equal(
    Object.prototype.hasOwnProperty.call(result.windowObject, '__bipOAuthCallback'),
    false
  );
  assert.equal(
    Object.prototype.hasOwnProperty.call(result.windowObject, 'takeInitialOAuthCallback'),
    false
  );
  assert.equal(
    JSON.stringify(Object.keys(result.windowObject)).includes('handoff123'),
    false
  );
  assert.equal(result.globalKeys.includes('__bipOAuthCallback'), false);
  assert.equal(result.globalKeys.includes('takeInitialOAuthCallback'), false);

  const history = fakeHistory();
  const consumed = consumeCallbackUrl(
    fakeLocation('/?api=http%3A%2F%2F127.0.0.1%3A8100', '/veja.html', '#topo'),
    history,
    { code: 'handoff123', error: '' }
  );
  assert.deepEqual(plain(consumed), { code: 'handoff123', error: '' });
  assert.deepEqual(history.calls, []);
});

test('10b. captura inicial trata oauth_error, código inválido e URL limpa', () => {
  const errorResult = runEarlyCallback({
    search: '?oauth_error=account_exists&manter=1',
    pathname: '/',
  });
  assert.deepEqual(plain(errorResult.consume()), { code: '', error: 'account_exists' });
  assert.deepEqual(errorResult.calls, ['/?manter=1']);

  const invalid = runEarlyCallback({
    search: `?oauth_code=${'a'.repeat(513)}&api=http%3A%2F%2Fapi`,
    pathname: '/',
  });
  assert.deepEqual(plain(invalid.consume()), { code: '', error: '' });
  assert.deepEqual(invalid.calls, ['/?api=http%3A%2F%2Fapi']);

  const clean = runEarlyCallback({ search: '?api=http%3A%2F%2Fapi', pathname: '/' });
  assert.deepEqual(plain(clean.consume()), { code: '', error: '' });
  assert.deepEqual(clean.calls, []);
});

test('10c. handoff não é exposto como variável global em veja.html', () => {
  assert.equal(html.includes('__bipOAuthCallback'), false);
  assert.equal(/\bwindow\s*\[[^\]]*oauth/i.test(html), false);
  assert.equal(/window\.[A-Za-z_$][\w$]*\s*=/.test(earlyBlock), false);
  assert.equal(earlyBlock.includes('window.location'), true);
  assert.equal(earlyBlock.includes('window.history'), true);
});

function loadCompleteOAuthCallback(initialResult) {
  const cbStart = html.indexOf('async function completeOAuthCallback() {');
  const cbEnd = html.indexOf('function switchAuthMode(mode) {', cbStart);
  assert.ok(cbStart >= 0 && cbEnd > cbStart, 'completeOAuthCallback não encontrado');
  const source = html.slice(cbStart, cbEnd);
  const calls = { exchange: [], applyTokens: [], setMe: [], clearTokens: 0, enterApp: 0 };
  const state = { screen: 'auth', authError: '', oauthProcessing: false };
  const sandbox = {
    takeInitialOAuthCallback: () => initialResult,
    BipOAuthFlow: context.window.BipOAuthFlow,
    state,
    renderAll() {},
    api: {
      auth: {
        async exchangeGoogle(code) {
          calls.exchange.push(code);
          return { access_token: 'access-1', refresh_token: 'refresh-1' };
        },
      },
      users: {
        async me() {
          return { id: 7, username: 'google-user' };
        },
      },
    },
    applyTokens(tokens) {
      calls.applyTokens.push(tokens);
    },
    setMe(user) {
      calls.setMe.push(user);
    },
    async enterApp() {
      calls.enterApp += 1;
    },
    http: {
      clearTokens() {
        calls.clearTokens += 1;
      },
    },
    apiErrorMessage(error, fallback) {
      return fallback;
    },
  };
  const ctx = vm.createContext(sandbox);
  vm.runInContext(source, ctx, { filename: 'veja.html#completeOAuthCallback' });
  return {
    run: () => vm.runInContext('completeOAuthCallback()', ctx),
    calls,
    state,
  };
}

test('11. callback completo troca o handoff privado por tokens e entra no app', async () => {
  const flow = loadCompleteOAuthCallback({ code: 'handoff123', error: '' });
  assert.equal(await flow.run(), true);
  assert.deepEqual(flow.calls.exchange, ['handoff123']);
  assert.deepEqual(flow.calls.applyTokens, [
    { access_token: 'access-1', refresh_token: 'refresh-1' },
  ]);
  assert.deepEqual(flow.calls.setMe, [{ id: 7, username: 'google-user' }]);
  assert.equal(flow.calls.enterApp, 1);
  assert.equal(flow.calls.clearTokens, 0);
  assert.equal(flow.state.oauthProcessing, false);
});

test('11b. callback completo trata erro sem trocar código e ausência de callback', async () => {
  const errorFlow = loadCompleteOAuthCallback({ code: '', error: 'cancelled' });
  assert.equal(await errorFlow.run(), true);
  assert.deepEqual(errorFlow.calls.exchange, []);
  assert.equal(errorFlow.calls.enterApp, 0);
  assert.match(errorFlow.state.authError, /cancelado/);

  const emptyFlow = loadCompleteOAuthCallback({ code: '', error: '' });
  assert.equal(await emptyFlow.run(), false);
  assert.deepEqual(emptyFlow.calls.exchange, []);
});
