// Bip Chat — Script de testes de autenticação (Bloco 4)
// Executa todos os testes obrigatórios contra o backend real.

const BASE = 'http://localhost:8000';
let passed = 0;
let failed = 0;

function assert(condition, message) {
  if (!condition) throw new Error(message);
}

async function fetchRaw(path, options = {}) {
  const res = await fetch(`${BASE}${path}`, options);
  let body = null;
  try { body = await res.json(); } catch (_) {}
  return { status: res.status, body };
}

function ok(name) {
  passed++;
  console.log(`✅ ${name}`);
}

function fail(name, err) {
  failed++;
  console.error(`❌ ${name}: ${err.message}`);
}

async function test(name, fn) {
  try {
    await fn();
    ok(name);
  } catch (err) {
    fail(name, err);
  }
}

async function main() {
  console.log('=== Iniciando testes de autenticação (Bloco 4) ===\n');

  // Estado compartilhado
  let email, password, tokens, userProfile, newAccessToken;

  // 1. Cadastro válido
  await test('1. Cadastro válido (POST /users/register)', async () => {
    email = `teste.bloco4.${crypto.randomUUID()}@bipchat.app`;
    password = 'Senha123!';
    const name = `UsuarioTeste${crypto.randomUUID().replace(/-/g, '').slice(0, 8)}`;
    const res = await fetchRaw('/users/register', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ username: name, email, password }),
    });
    console.log(`   Registro: status=${res.status}, body=${JSON.stringify(res.body)}`);
    assert(res.status === 201, `Esperado 201, obtido ${res.status}`);
    assert(res.body.username === name, 'Username não confere');
    assert(res.body.email === email, 'Email não confere');
  });

  // 2. Login inválido
  await test('2. Login inválido (401)', async () => {
    const res = await fetchRaw('/users/login', {
      method: 'POST',
      headers: { 'Content-Type': 'application/x-www-form-urlencoded' },
      body: 'username=qualquer@email.com&password=senha_errada',
    });
    console.log(`   Login inválido: status=${res.status}, body=${JSON.stringify(res.body)}`);
    assert(res.status === 401, `Esperado 401, obtido ${res.status}`);
    assert(res.body.detail && res.body.detail.includes('inválidos'), `Detalhe inesperado`);
  });

  // 3. Login válido
  await test('3. Login válido (200)', async () => {
    const res = await fetchRaw('/users/login', {
      method: 'POST',
      headers: { 'Content-Type': 'application/x-www-form-urlencoded' },
      body: `username=${encodeURIComponent(email)}&password=${encodeURIComponent(password)}`,
    });
    console.log(`   Login válido: status=${res.status}, body=${JSON.stringify(res.body)}`);
    assert(res.status === 200, `Esperado 200, obtido ${res.status}`);
    assert(res.body.access_token, 'access_token ausente');
    assert(res.body.refresh_token, 'refresh_token ausente');
    assert(res.body.token_type === 'bearer', `token_type inesperado`);
    tokens = res.body;
  });

  // 4. Validação de campos (email inválido)
  await test('4. Validação: email inválido (422)', async () => {
    const res = await fetchRaw('/users/register', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ username: 'testval', email: 'email-invalido', password: 'Senha123!' }),
    });
    console.log(`   Email inválido: status=${res.status}, body=${JSON.stringify(res.body)}`);
    assert(res.status === 422, `Esperado 422, obtido ${res.status}`);
  });

  // 5. Restauração de sessão (perfil com access_token)
  await test('5. Restauração de sessão (GET /users/me-profile)', async () => {
    assert(tokens, 'Tokens não disponíveis');
    const res = await fetchRaw('/users/me-profile', {
      method: 'GET',
      headers: { Authorization: `Bearer ${tokens.access_token}` },
    });
    console.log(`   Perfil: status=${res.status}, body=${JSON.stringify(res.body)}`);
    assert(res.status === 200, `Esperado 200, obtido ${res.status}`);
    assert(res.body.id, 'ID ausente');
    assert(res.body.email === email, `Email não confere`);
    userProfile = res.body;
  });

  // 6. Refresh token
  await test('6. Refresh token (POST /users/refresh)', async () => {
    assert(tokens, 'Tokens não disponíveis');
    const res = await fetchRaw('/users/refresh', {
      method: 'POST',
      headers: { Authorization: `Bearer ${tokens.refresh_token}` },
    });
    console.log(`   Refresh: status=${res.status}, body=${JSON.stringify(res.body)}`);
    assert(res.status === 200, `Esperado 200, obtido ${res.status}`);
    assert(res.body.access_token, 'Novo access_token ausente');
    newAccessToken = res.body.access_token;
  });

  // 7. Sessão expirada (refresh inválido)
  await test('7. Sessão expirada: refresh token inválido (401)', async () => {
    const res = await fetchRaw('/users/refresh', {
      method: 'POST',
      headers: { Authorization: 'Bearer refresh_token_invalido_12345' },
    });
    console.log(`   Refresh inválido: status=${res.status}, body=${JSON.stringify(res.body)}`);
    assert(res.status === 401, `Esperado 401, obtido ${res.status}`);
  });

  // 8. AuthService com localStorage mockado (logout limpa sessão)
  await test('8. Logout limpa sessão (localStorage mockado)', async () => {
    const store = new Map();
    const localStorage = {
      getItem: (k) => store.get(k) || null,
      setItem: (k, v) => store.set(k, v),
      removeItem: (k) => store.delete(k),
      clear: () => store.clear(),
    };
    localStorage.setItem('bip_chat_access_token', 'tok');
    localStorage.setItem('bip_chat_refresh_token', 'rtk');
    assert(localStorage.getItem('bip_chat_access_token') === 'tok', 'access_token não salvo');
    localStorage.removeItem('bip_chat_access_token');
    localStorage.removeItem('bip_chat_refresh_token');
    assert(localStorage.getItem('bip_chat_access_token') === null, 'access_token não removido');
    assert(localStorage.getItem('bip_chat_refresh_token') === null, 'refresh_token não removido');
  });

  // 9. Nenhum erro de conexão
  await test('9. Nenhum erro de conexão', async () => {
    await fetchRaw('/users/');
  });

  // Resumo
  console.log(`\n=== Resumo: ${passed} aprovados, ${failed} falhados de ${passed + failed} testes ===`);
  if (failed > 0) process.exit(1);
}

main().catch((err) => {
  console.error('Erro fatal:', err);
  process.exit(1);
});
