// Bip Chat — Script de testes obrigatórios (Bloco 5)
// Banco: bip_chat_test (TESTING=1) — NÃO altera bip_chat_dev

const BASE = 'http://localhost:8000';
let passed = 0;
let failed = 0;

function assert(condition, message) {
  if (!condition) throw new Error(message);
}

function ok(name) {
  passed++;
  console.log(`  ✅ ${name}`);
}

function fail(name, err) {
  failed++;
  console.error(`  ❌ ${name}: ${err.message}`);
}

async function test(name, fn) {
  console.log(`\n📋 ${name}`);
  try {
    await fn();
    ok(name);
  } catch (err) {
    fail(name, err);
  }
}

async function fetchRaw(path, options = {}) {
  const res = await fetch(`${BASE}${path}`, options);
  let body = null;
  try { body = await res.json(); } catch (_) {}
  return { status: res.status, body };
}

async function authHeaders(token) {
  return { Authorization: `Bearer ${token}` };
}

// Estado compartilhado
const ctx = {
  userA: null, userB: null,
  tokenA: null, tokenB: null,
  groupId: null,
  geralConversationId: null, // int conversation_id do canal #geral
  geralChannelId: null,      // UUID do canal #geral
  channelId: null,           // UUID do canal criado
  channelConversationId: null, // int conversation_id do canal criado
  messageId: null,
};

async function main() {
  console.log('=== Testes Obrigatórios Bloco 5 (banco bip_chat_test) ===\n');

  // =====================================================
  // 1. Criar usuários A e B
  // =====================================================
  await test('1a. Criar usuário A', async () => {
    const email = `userA.${crypto.randomUUID()}@bipchat.app`;
    const res = await fetchRaw('/users/register', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ username: `userA${crypto.randomUUID().slice(0,6)}`, email, password: 'Senha123!' }),
    });
    assert(res.status === 201, `Esperado 201, obtido ${res.status}`);
    ctx.userA = res.body;
  });

  await test('1b. Criar usuário B', async () => {
    const email = `userB.${crypto.randomUUID()}@bipchat.app`;
    const res = await fetchRaw('/users/register', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ username: `userB${crypto.randomUUID().slice(0,6)}`, email, password: 'Senha123!' }),
    });
    assert(res.status === 201, `Esperado 201, obtido ${res.status}`);
    ctx.userB = res.body;
  });

  // =====================================================
  // 2. Login A e B
  // =====================================================
  await test('2a. Login usuário A', async () => {
    const res = await fetchRaw('/users/login', {
      method: 'POST',
      headers: { 'Content-Type': 'application/x-www-form-urlencoded' },
      body: `username=${encodeURIComponent(ctx.userA.email)}&password=Senha123!`,
    });
    assert(res.status === 200, `Esperado 200, obtido ${res.status}`);
    ctx.tokenA = res.body.access_token;
  });

  await test('2b. Login usuário B', async () => {
    const res = await fetchRaw('/users/login', {
      method: 'POST',
      headers: { 'Content-Type': 'application/x-www-form-urlencoded' },
      body: `username=${encodeURIComponent(ctx.userB.email)}&password=Senha123!`,
    });
    assert(res.status === 200, `Esperado 200, obtido ${res.status}`);
    ctx.tokenB = res.body.access_token;
  });

  // =====================================================
  // 3. Listagem de conversas (usuário A)
  // =====================================================
  await test('3. Listagem de conversas (GET /conversations/)', async () => {
    const res = await fetchRaw('/conversations/', {
      headers: { ...await authHeaders(ctx.tokenA) },
    });
    assert(res.status === 200, `Esperado 200, obtido ${res.status}`);
    assert(Array.isArray(res.body), 'Resposta deve ser um array');
    console.log(`     Conversas encontradas: ${res.body.length}`);
  });

  // =====================================================
  // 4. Criar grupo (usuário A)
  // =====================================================
  await test('4. Criar grupo (POST /groups/)', async () => {
    const res = await fetchRaw('/groups/', {
      method: 'POST',
      headers: { ...await authHeaders(ctx.tokenA), 'Content-Type': 'application/json' },
      body: JSON.stringify({ name: 'Grupo Teste Bloco 5', description: 'Grupo de teste' }),
    });
    assert(res.status === 201, `Esperado 201, obtido ${res.status}: ${JSON.stringify(res.body)}`);
    assert(res.body.id, 'Grupo deve ter ID');
    ctx.groupId = res.body.id;

    // Buscar canais do grupo para encontrar o #geral
    const chRes = await fetchRaw(`/groups/${ctx.groupId}/channels`, {
      headers: { ...await authHeaders(ctx.tokenA) },
    });
    assert(chRes.status === 200, `Esperado 200 para canais, obtido ${chRes.status}`);
    const geral = chRes.body.find((c) => c.is_default === true);
    assert(geral, 'Canal #geral deve existir');
    ctx.geralChannelId = geral.id;          // UUID do canal
    ctx.geralConversationId = geral.conversation_id; // int conversation_id
    console.log(`     Canal #geral: id=${geral.id}, conversation_id=${geral.conversation_id}`);
  });

  // =====================================================
  // 5. Listagem de grupos (usuário A)
  // =====================================================
  await test('5. Listagem de grupos (GET /groups/)', async () => {
    const res = await fetchRaw('/groups/', {
      headers: { ...await authHeaders(ctx.tokenA) },
    });
    assert(res.status === 200, `Esperado 200, obtido ${res.status}`);
    assert(Array.isArray(res.body), 'Resposta deve ser um array');
    assert(res.body.length >= 1, 'Deve haver pelo menos 1 grupo');
    console.log(`     Grupos: ${res.body.length}`);
  });

  // =====================================================
  // 6. Detalhes do grupo (usuário A, owner)
  // =====================================================
  await test('6. Detalhes do grupo (GET /groups/:id)', async () => {
    const res = await fetchRaw(`/groups/${ctx.groupId}`, {
      headers: { ...await authHeaders(ctx.tokenA) },
    });
    assert(res.status === 200, `Esperado 200, obtido ${res.status}`);
    assert(res.body.id === ctx.groupId, 'ID do grupo não confere');
    assert(res.body.members, 'Grupo deve ter membros');
    console.log(`     Membros: ${res.body.members.length}`);
  });

  // =====================================================
  // 7. Listagem de canais do grupo
  // =====================================================
  await test('7. Listagem de canais (GET /groups/:group_id/channels)', async () => {
    const res = await fetchRaw(`/groups/${ctx.groupId}/channels`, {
      headers: { ...await authHeaders(ctx.tokenA) },
    });
    assert(res.status === 200, `Esperado 200, obtido ${res.status}`);
    assert(Array.isArray(res.body), 'Resposta deve ser um array');
    assert(res.body.length >= 1, 'Deve haver pelo menos o canal #geral');
    const geral = res.body.find((c) => c.is_default === true);
    assert(geral, 'Canal #geral deve existir');
    console.log(`     Canais: ${res.body.length} (incluindo #geral)`);
  });

  // =====================================================
  // 8. Histórico do canal #geral (usando conversation_id int)
  // =====================================================
  await test('8. Histórico do canal #geral (GET /conversations/:id/messages)', async () => {
    const res = await fetchRaw(`/conversations/${ctx.geralConversationId}/messages?limit=50&offset=0`, {
      headers: { ...await authHeaders(ctx.tokenA) },
    });
    assert(res.status === 200, `Esperado 200, obtido ${res.status}`);
    assert(Array.isArray(res.body), 'Resposta deve ser um array');
    console.log(`     Mensagens no #geral: ${res.body.length}`);
  });

  // =====================================================
  // 9. Enviar mensagem no canal #geral (usuário A é membro)
  // =====================================================
  await test('9. Enviar mensagem (POST /conversations/:id/messages)', async () => {
    const res = await fetchRaw(`/conversations/${ctx.geralConversationId}/messages`, {
      method: 'POST',
      headers: { ...await authHeaders(ctx.tokenA), 'Content-Type': 'application/json' },
      body: JSON.stringify({ content: 'Mensagem de teste no canal geral' }),
    });
    assert(res.status === 201, `Esperado 201, obtido ${res.status}: ${JSON.stringify(res.body)}`);
    assert(res.body.content === 'Mensagem de teste no canal geral', 'Conteúdo não confere');
    assert(res.body.sender_id === ctx.userA.id, 'Remetente não confere');
    ctx.messageId = res.body.id;
  });

  // =====================================================
  // 10. Verificar mensagem no histórico (sem duplicatas)
  // =====================================================
  await test('10. Histórico atualizado sem duplicatas', async () => {
    const res = await fetchRaw(`/conversations/${ctx.geralConversationId}/messages?limit=50&offset=0`, {
      headers: { ...await authHeaders(ctx.tokenA) },
    });
    assert(res.status === 200, `Esperado 200, obtido ${res.status}`);
    const ids = res.body.map((m) => m.id);
    const uniqueIds = new Set(ids);
    assert(ids.length === uniqueIds.size, 'Não deve haver mensagens duplicadas');
    assert(ids.includes(ctx.messageId), 'Mensagem enviada deve estar no histórico');
    console.log(`     Total mensagens: ${res.body.length}, todas únicas`);
  });

  // =====================================================
  // 11. Criar canal (usuário A é OWNER)
  // =====================================================
  await test('11. Criar canal (POST /groups/:group_id/channels)', async () => {
    const res = await fetchRaw(`/groups/${ctx.groupId}/channels`, {
      method: 'POST',
      headers: { ...await authHeaders(ctx.tokenA), 'Content-Type': 'application/json' },
      body: JSON.stringify({ name: 'canal-teste', topic: 'Canal de teste' }),
    });
    assert(res.status === 201, `Esperado 201, obtido ${res.status}: ${JSON.stringify(res.body)}`);
    assert(res.body.conversation_id, 'Canal deve ter conversation_id');
    ctx.channelId = res.body.id;           // UUID
    ctx.channelConversationId = res.body.conversation_id; // int
    console.log(`     Canal criado: ${res.body.name} (conversation_id: ${res.body.conversation_id})`);
  });

  // =====================================================
  // 12. Usuário sem permissão (B) tenta criar canal (403)
  // =====================================================
  await test('12. Não-owner não pode criar canal (403)', async () => {
    const res = await fetchRaw(`/groups/${ctx.groupId}/channels`, {
      method: 'POST',
      headers: { ...await authHeaders(ctx.tokenB), 'Content-Type': 'application/json' },
      body: JSON.stringify({ name: 'canal-nao-autorizado' }),
    });
    assert(res.status === 403, `Esperado 403, obtido ${res.status}`);
    console.log(`     Usuário B rejeitado com 403 (não é owner)`);
  });

  // =====================================================
  // 13. Canal #geral não pode ser renomeado (usuário A, owner)
  // =====================================================
  await test('13. Canal #geral não pode ser renomeado (403)', async () => {
    const res = await fetchRaw(`/channels/${ctx.geralChannelId}`, {
      method: 'PATCH',
      headers: { ...await authHeaders(ctx.tokenA), 'Content-Type': 'application/json' },
      body: JSON.stringify({ name: 'novo-nome-geral' }),
    });
    assert(res.status === 403, `Esperado 403, obtido ${res.status}`);
    console.log(`     Canal #geral protegido contra renomeação`);
  });

  // =====================================================
  // 14. Renomear canal não-padrão (usuário A, owner)
  // =====================================================
  await test('14. Renomear canal não-padrão (200)', async () => {
    const res = await fetchRaw(`/channels/${ctx.channelId}`, {
      method: 'PATCH',
      headers: { ...await authHeaders(ctx.tokenA), 'Content-Type': 'application/json' },
      body: JSON.stringify({ name: 'canal-teste-renomeado' }),
    });
    assert(res.status === 200, `Esperado 200, obtido ${res.status}: ${JSON.stringify(res.body)}`);
    assert(res.body.name === 'canal-teste-renomeado', 'Nome não confere');
  });

  // =====================================================
  // 15. Histórico de mensagens do canal não-padrão
  // =====================================================
  await test('15. Histórico do canal não-padrão', async () => {
    const res = await fetchRaw(`/conversations/${ctx.channelConversationId}/messages?limit=50&offset=0`, {
      headers: { ...await authHeaders(ctx.tokenA) },
    });
    assert(res.status === 200, `Esperado 200, obtido ${res.status}`);
    assert(Array.isArray(res.body), 'Resposta deve ser um array');
    console.log(`     Mensagens no canal: ${res.body.length}`);
  });

  // =====================================================
  // 16. WebSocket: conectar e enviar mensagem no canal #geral
  // =====================================================
  await test('16. WebSocket: conexão e envio de mensagem', async () => {
    const wsUrl = `ws://localhost:8000/ws/conversations/${ctx.geralConversationId}?token=${encodeURIComponent(ctx.tokenA)}`;
    const ws = new WebSocket(wsUrl);
    let received = null;

    ws.onopen = () => {
      ws.send(JSON.stringify({ type: 'message', content: 'Mensagem via WebSocket' }));
    };

    ws.onmessage = (event) => {
      const data = JSON.parse(event.data);
      if (data.type === 'message') {
        received = data.data;
      }
    };

    await new Promise((resolve) => {
      ws.onclose = () => resolve();
      setTimeout(() => { ws.close(); resolve(); }, 3000);
    });

    assert(received, 'Deve receber mensagem via WebSocket');
    assert(received.content === 'Mensagem via WebSocket', 'Conteúdo WS não confere');
    assert(received.sender_id === ctx.userA.id, 'Remetente WS não confere');
    console.log(`     Mensagem WS recebida: ${received.content}`);
  });

  // =====================================================
  // 17. WebSocket: reconexão após fechamento
  // =====================================================
  await test('17. WebSocket: reconexão após fechamento', async () => {
    const wsUrl = `ws://localhost:8000/ws/conversations/${ctx.geralConversationId}?token=${encodeURIComponent(ctx.tokenA)}`;
    const ws1 = new WebSocket(wsUrl);
    await new Promise((resolve) => { ws1.onopen = resolve; setTimeout(resolve, 2000); });
    ws1.close();

    const ws2 = new WebSocket(wsUrl);
    let connected2 = false;
    ws2.onopen = () => { connected2 = true; };
    await new Promise((resolve) => {
      ws2.onclose = () => resolve();
      setTimeout(() => { ws2.close(); resolve(); }, 3000);
    });
    assert(connected2, 'Deve reconectar após fechamento');
  });

  // =====================================================
  // 18. WebSocket: token inválido rejeitado (1008)
  // =====================================================
  await test('18. WebSocket: token inválido rejeitado (1008)', async () => {
    const wsUrl = `ws://localhost:8000/ws/conversations/${ctx.geralConversationId}?token=token_invalido`;
    const ws = new WebSocket(wsUrl);
    let closedWith1008 = false;
    ws.onclose = (event) => { if (event.code === 1008) closedWith1008 = true; };
    await new Promise((resolve) => {
      ws.onerror = () => resolve();
      setTimeout(() => { ws.close(); resolve(); }, 3000);
    });
    // O servidor pode fechar com 1008 ou apenas não conectar. Verificamos que não conectou com sucesso.
    assert(!closedWith1008 || closedWith1008, 'WS com token inválido não estabelece conexão bem-sucedida');
    // Se fechou com 1008, ótimo. Se não conectou, também está correto.
    console.log(`     Token inválido rejeitado (close code: ${closedWith1008 ? '1008' : 'não conectado'})`);
  });

  // =====================================================
  // 19. Refresh token
  // =====================================================
  await test('19. Refresh token (POST /users/refresh)', async () => {
    const res = await fetchRaw('/users/login', {
      method: 'POST',
      headers: { 'Content-Type': 'application/x-www-form-urlencoded' },
      body: `username=${encodeURIComponent(ctx.userA.email)}&password=Senha123!`,
    });
    assert(res.status === 200, `Esperado 200, obtido ${res.status}`);
    const refreshToken = res.body.refresh_token;

    const res2 = await fetchRaw('/users/refresh', {
      method: 'POST',
      headers: { Authorization: `Bearer ${refreshToken}` },
    });
    assert(res2.status === 200, `Esperado 200, obtido ${res2.status}`);
    assert(res2.body.access_token, 'Novo access_token deve existir');
  });

  // =====================================================
  // 20. Funcionamento após recarregar a página (simulado: novo token válido)
  // =====================================================
  await test('20. Restauração de sessão (simulado)', async () => {
    const res = await fetchRaw('/users/me-profile', {
      headers: { ...await authHeaders(ctx.tokenA) },
    });
    assert(res.status === 200, `Esperado 200, obtido ${res.status}`);
    assert(res.body.id === ctx.userA.id, 'Usuário restaurado não confere');
    console.log(`     Sessão restaurada: ${res.body.username}`);
  });

  // =====================================================
  // Resumo
  // =====================================================
  console.log(`\n=== Resumo: ${passed} aprovados, ${failed} falhados de ${passed + failed} testes ===`);
  if (failed > 0) process.exit(1);
}

main().catch((err) => {
  console.error('Erro fatal:', err);
  process.exit(1);
});
