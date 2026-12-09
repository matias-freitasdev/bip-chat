// Testes do heartbeat de aplicação dos WebSockets (BipWsHeartbeat).
// Executar com:
//   node --test tests/frontend/ws_heartbeat.test.mjs
//
// O bloco testado é extraído de veja.html (mesma lógica de produção) e roda
// em vm com timers falsos, sem esperas reais.

import test from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { fileURLToPath } from 'node:url';
import { dirname, join } from 'node:path';
import vm from 'node:vm';

const here = dirname(fileURLToPath(import.meta.url));
const html = readFileSync(join(here, '..', '..', 'veja.html'), 'utf8');

const START = '// ==== BIP_WS_HEARTBEAT_START ====';
const END = '// ==== BIP_WS_HEARTBEAT_END ====';
const start = html.indexOf(START);
const end = html.indexOf(END);
assert.ok(start >= 0 && end > start, 'bloco BIP_WS_HEARTBEAT não encontrado em veja.html');
const source = html.slice(start, end);

const context = vm.createContext({ window: {} });
vm.runInContext(source, context, { filename: 'veja.html#BipWsHeartbeat' });
const { createHeartbeat, computeReconnectDelay, planReconnectAfterRefresh } =
  context.window.BipWsHeartbeat;

const SESSION_START = '// ==== BIP_SOCKET_SESSION_START ====';
const SESSION_END = '// ==== BIP_SOCKET_SESSION_END ====';
const sessionStart = html.indexOf(SESSION_START);
const sessionEnd = html.indexOf(SESSION_END);
assert.ok(sessionStart >= 0 && sessionEnd > sessionStart, 'bloco BIP_SOCKET_SESSION não encontrado em veja.html');
vm.runInContext(html.slice(sessionStart, sessionEnd), context, {
  filename: 'veja.html#BipSocketSession',
});
const { planSocketEvent, pruneIntentionalDisconnects } = context.window.BipSocketSession;

// Aplica o evento somente quando a decisão real permitir.
const applySocketEvent = (descriptor, state, event) => {
  if (planSocketEvent(descriptor) !== 'process') return state;
  return { ...state, events: [...state.events, event] };
};

// Relógio controlado com setInterval/setTimeout determinísticos.
const createFakeTimers = (startAt = 0) => {
  let current = startAt;
  let nextId = 1;
  const tasks = new Map();

  const schedule = (fn, delay, repeat) => {
    const id = nextId++;
    tasks.set(id, { fn, at: current + Math.max(0, Number(delay) || 0), repeat });
    return id;
  };
  const clear = (id) => { tasks.delete(id); };

  const advance = (ms) => {
    const target = current + ms;
    while (true) {
      let due = null;
      for (const [id, task] of tasks) {
        if (task.at <= target && (!due || task.at < due.task.at)) due = { id, task };
      }
      if (!due) break;
      const { id, task } = due;
      current = task.at;
      if (task.repeat) task.at = current + task.repeat;
      else tasks.delete(id);
      task.fn();
    }
    current = target;
  };

  return {
    now: () => current,
    setInterval: (fn, ms) => schedule(fn, ms, ms),
    setTimeout: (fn, ms) => schedule(fn, ms, null),
    clearInterval: clear,
    clearTimeout: clear,
    advance,
    pending: () => tasks.size,
  };
};

const setup = ({ timers = createFakeTimers(), sendResult = true } = {}) => {
  const sent = [];
  const timeouts = [];
  const state = { open: sendResult };
  const heartbeat = createHeartbeat({
    intervalMs: 25000,
    ackTimeoutMs: 10000,
    now: () => timers.now(),
    setIntervalFn: timers.setInterval,
    clearIntervalFn: timers.clearInterval,
    setTimeoutFn: timers.setTimeout,
    clearTimeoutFn: timers.clearTimeout,
    send: (payload) => {
      if (!state.open) return false;
      sent.push(payload);
      return true;
    },
    onTimeout: () => timeouts.push(timers.now()),
  });
  return { timers, sent, timeouts, heartbeat, state };
};

test('1. heartbeat é enviado somente com a conexão aberta', () => {
  const { timers, sent, timeouts, heartbeat, state } = setup();
  state.open = false;
  heartbeat.start();

  timers.advance(25000);
  assert.equal(sent.length, 0, 'nada é enviado com a conexão fechada');

  timers.advance(10000);
  assert.equal(timeouts.length, 0, 'sem envio não há timeout de ACK');

  state.open = true;
  timers.advance(25000);
  assert.equal(sent.length, 1);
  assert.equal(sent[0].type, 'heartbeat');
  assert.equal(typeof sent[0].data.timestamp, 'number');
});

test('2. ACK correspondente limpa o timeout', () => {
  const { timers, sent, timeouts, heartbeat } = setup();
  heartbeat.start();
  timers.advance(25000);

  assert.equal(sent.length, 1);
  assert.equal(heartbeat.ack(sent[0].data.timestamp), true);
  assert.equal(heartbeat.getState().pendingTimestamp, null);

  timers.advance(10000);
  assert.equal(timeouts.length, 0, 'ACK não deve deixar o timeout disparar');
});

test('3. timeout de ACK dispara onTimeout', () => {
  const { timers, timeouts, heartbeat } = setup();
  heartbeat.start();

  timers.advance(25000 + 10000);
  assert.equal(timeouts.length, 1);
  assert.equal(heartbeat.getState().pendingTimestamp, null);
});

test('4. timers não são duplicados ao iniciar mais de uma vez', () => {
  const { timers, sent, heartbeat } = setup();
  assert.equal(heartbeat.start(), true);
  assert.equal(heartbeat.start(), false);

  timers.advance(25000);
  assert.equal(sent.length, 1, 'um único intervalo ativo');
  assert.equal(timers.pending(), 2, 'intervalo + timeout de ACK');
});

test('5. stop limpa os timers', () => {
  const { timers, sent, timeouts, heartbeat } = setup();
  heartbeat.start();
  timers.advance(25000);
  heartbeat.stop();

  timers.advance(60000);
  assert.equal(sent.length, 1);
  assert.equal(timeouts.length, 0);
  assert.equal(heartbeat.getState().running, false);
});

test('6. heartbeats de conexões diferentes são independentes', () => {
  const timers = createFakeTimers();
  const first = setup({ timers });
  const second = setup({ timers });

  first.heartbeat.start();
  second.heartbeat.start();
  timers.advance(25000);
  assert.equal(first.sent.length, 1);
  assert.equal(second.sent.length, 1);

  // ACK de um não afeta o timeout do outro.
  first.heartbeat.ack(first.sent[0].data.timestamp);
  timers.advance(10000);
  assert.equal(first.timeouts.length, 0);
  assert.equal(second.timeouts.length, 1);

  // Parar um não para o outro.
  second.heartbeat.stop();
  first.heartbeat.stop();
});

test('7. ACK antigo/incorreto é ignorado', () => {
  const { timers, sent, timeouts, heartbeat } = setup();
  heartbeat.start();
  timers.advance(25000);

  assert.equal(heartbeat.ack(sent[0].data.timestamp + 1), false);
  timers.advance(10000);
  assert.equal(timeouts.length, 1, 'timeout continua válido para o ACK pendente');
});

test('8. backoff exponencial com jitter é determinístico e limitado', () => {
  assert.equal(computeReconnectDelay(0, () => 0), 500);
  assert.equal(computeReconnectDelay(0, () => 1), 1000);
  assert.equal(computeReconnectDelay(1, () => 0), 1000);
  assert.equal(computeReconnectDelay(1, () => 1), 2000);
  assert.equal(computeReconnectDelay(50, () => 1), 30000);
  assert.equal(computeReconnectDelay(50, () => 0), 15000);
  assert.equal(computeReconnectDelay(-5, () => 0), 500);

  const a = computeReconnectDelay(3, () => 0.3);
  const b = computeReconnectDelay(3, () => 0.3);
  assert.equal(a, b, 'mesma entrada produz o mesmo atraso');
  assert.ok(a >= 4000 && a <= 8000);
});

test('9. heartbeat não provoca renderização nem toca no store', () => {
  assert.equal(source.includes('renderApp'), false);
  assert.equal(source.includes('store.'), false);
  assert.equal(source.includes('setState'), false);

  const { timers, sent, timeouts, heartbeat } = setup();
  heartbeat.start();
  timers.advance(25000);
  heartbeat.ack(sent[0].data.timestamp);
  assert.equal(timeouts.length, 0);
});

test('10. ACK sem heartbeat pendente retorna false', () => {
  const { heartbeat } = setup();
  heartbeat.start();
  assert.equal(heartbeat.ack(123), false);
  assert.equal(heartbeat.getState().pendingTimestamp, null);
  heartbeat.stop();
});

test('11. ACK duplicado retorna false na segunda vez', () => {
  const { timers, sent, heartbeat } = setup();
  heartbeat.start();
  timers.advance(25000);

  assert.equal(heartbeat.ack(sent[0].data.timestamp), true);
  assert.equal(heartbeat.ack(sent[0].data.timestamp), false);
});

test('12. ACK depois do timeout retorna false', () => {
  const { timers, sent, heartbeat } = setup();
  heartbeat.start();
  timers.advance(25000 + 10000);
  assert.equal(heartbeat.ack(sent[0].data.timestamp), false);
});

test('13. ACK depois de stop retorna false', () => {
  const { timers, sent, heartbeat } = setup();
  heartbeat.start();
  timers.advance(25000);
  heartbeat.stop();
  assert.equal(heartbeat.ack(sent[0].data.timestamp), false);
});

test('14. plano de reconexão após refresh do token', () => {
  // Sucesso.
  assert.equal(
    planReconnectAfterRefresh({ refreshOk: true, hasSession: true, intentionalClose: false }),
    'connect'
  );
  // Falha transitória com sessão ainda presente: reagenda.
  assert.equal(
    planReconnectAfterRefresh({ refreshOk: false, hasSession: true, intentionalClose: false }),
    'retry'
  );
  // Erro definitivo (sessão inválida/removida): para.
  assert.equal(
    planReconnectAfterRefresh({ refreshOk: false, hasSession: false, intentionalClose: false }),
    'stop'
  );
  // Logout durante a tentativa: para, mesmo com refresh aparentemente ok.
  assert.equal(
    planReconnectAfterRefresh({ refreshOk: true, hasSession: true, intentionalClose: true }),
    'stop'
  );
  assert.equal(
    planReconnectAfterRefresh({ refreshOk: false, hasSession: true, intentionalClose: true }),
    'stop'
  );
});

test('15. beatNow envia imediatamente sem criar intervalo duplicado', () => {
  const { timers, sent, heartbeat } = setup();
  heartbeat.start();
  timers.advance(5000);
  assert.equal(sent.length, 0);

  assert.equal(heartbeat.beatNow(), true);
  assert.equal(sent.length, 1);
  heartbeat.ack(sent[0].data.timestamp);

  // O intervalo original continua ativo (sem segundo intervalo).
  timers.advance(20000);
  assert.equal(sent.length, 2);
  heartbeat.stop();
});

test('16. beatNow após stop não envia', () => {
  const { sent, heartbeat } = setup();
  heartbeat.start();
  heartbeat.stop();
  assert.equal(heartbeat.beatNow(), false);
  assert.equal(sent.length, 0);
});

test('17. conversa: evento do socket atual é processado', () => {
  const socket = {};
  const descriptor = {
    connectionSocket: socket,
    eventSocket: socket,
    connectionUserId: 1,
    sessionUserId: 1,
  };
  assert.equal(planSocketEvent(descriptor), 'process');

  const state = { events: [] };
  const next = applySocketEvent(descriptor, state, { id: 1 });
  assert.deepEqual(next.events, [{ id: 1 }]);
});

test('18. conversa: evento de socket antigo é ignorado sem alterar estado', () => {
  const current = {};
  const old = {};
  const descriptor = {
    connectionSocket: current,
    eventSocket: old,
    connectionUserId: 1,
    sessionUserId: 1,
  };
  const state = { events: [{ id: 0 }] };

  assert.equal(planSocketEvent(descriptor), 'ignore');
  assert.equal(applySocketEvent(descriptor, state, { id: 1 }), state);
});

test('19. conversa: evento após logout ou login em outra conta é ignorado', () => {
  const socket = {};
  // Logout: mesma conexão, mas a sessão não tem mais usuário.
  assert.equal(
    planSocketEvent({
      connectionSocket: socket,
      eventSocket: socket,
      connectionUserId: 1,
      sessionUserId: null,
    }),
    'ignore'
  );
  // Login em outra conta.
  assert.equal(
    planSocketEvent({
      connectionSocket: socket,
      eventSocket: socket,
      connectionUserId: 1,
      sessionUserId: 2,
    }),
    'ignore'
  );
});

test('20. conversa: socket antigo após reconexão é ignorado; o atual segue funcionando', () => {
  const oldSocket = {};
  const newSocket = {};
  const stale = {
    connectionSocket: newSocket,
    eventSocket: oldSocket,
    connectionUserId: 1,
    sessionUserId: 1,
  };
  assert.equal(planSocketEvent(stale), 'ignore');

  const current = {
    connectionSocket: newSocket,
    eventSocket: newSocket,
    connectionUserId: 1,
    sessionUserId: 1,
  };
  assert.equal(planSocketEvent(current), 'process');
});

test('21. conversa: socket antigo de uma conversa não interfere em outra', () => {
  const socketA = {};
  const socketB = {};
  const oldA = {};

  assert.equal(
    planSocketEvent({
      connectionSocket: socketA,
      eventSocket: oldA,
      connectionUserId: 1,
      sessionUserId: 1,
    }),
    'ignore'
  );
  assert.equal(
    planSocketEvent({
      connectionSocket: socketB,
      eventSocket: socketB,
      connectionUserId: 1,
      sessionUserId: 1,
    }),
    'process'
  );
});

test('22. notificação: evento do socket atual é processado e do antigo é ignorado', () => {
  const current = {};
  const old = {};

  const processed = {
    connectionSocket: current,
    eventSocket: current,
    connectionUserId: 1,
    sessionUserId: 1,
  };
  assert.equal(planSocketEvent(processed), 'process');
  const state = { events: [] };
  assert.deepEqual(applySocketEvent(processed, state, { id: 1 }).events, [{ id: 1 }]);

  const stale = {
    connectionSocket: current,
    eventSocket: old,
    connectionUserId: 1,
    sessionUserId: 1,
  };
  assert.equal(planSocketEvent(stale), 'ignore');
  assert.equal(applySocketEvent(stale, state, { id: 2 }), state);
});

test('23. notificação: evento antigo após logout, outra conta ou reconexão é ignorado', () => {
  const socket = {};
  assert.equal(
    planSocketEvent({ connectionSocket: socket, eventSocket: socket, connectionUserId: 1, sessionUserId: null }),
    'ignore'
  );
  assert.equal(
    planSocketEvent({ connectionSocket: socket, eventSocket: socket, connectionUserId: 1, sessionUserId: 2 }),
    'ignore'
  );

  const newSocket = {};
  assert.equal(
    planSocketEvent({ connectionSocket: newSocket, eventSocket: socket, connectionUserId: 1, sessionUserId: 1 }),
    'ignore'
  );
  // O socket atual continua funcionando.
  assert.equal(
    planSocketEvent({ connectionSocket: newSocket, eventSocket: newSocket, connectionUserId: 1, sessionUserId: 1 }),
    'process'
  );
});

test('24. A4: poda remove marcadores sem socket e sem timer, preservando os protegidos', () => {
  const markers = new Set([1, 2, 3]);
  const withSocket = new Set([2]);
  const withTimer = new Set([3]);

  const pruned = pruneIntentionalDisconnects(
    markers,
    (id) => withSocket.has(id) || withTimer.has(id)
  );

  assert.deepEqual(Array.from(pruned), [2, 3]);
  // Set original não é mutado.
  assert.deepEqual(Array.from(markers), [1, 2, 3]);
});

test('25. A4: poda é idempotente e não afeta conversas protegidas', () => {
  const markers = new Set([1, 2]);
  const first = pruneIntentionalDisconnects(markers, (id) => id === 2);
  const second = pruneIntentionalDisconnects(first, (id) => id === 2);

  assert.deepEqual(Array.from(first), [2]);
  assert.deepEqual(Array.from(second), [2]);
});

test('26. A4: após logout/login marcadores de conversas removidas são podados', () => {
  // Após logout, marcadores existem para as conversas antigas.
  const markers = new Set([10, 11, 12]);
  // No novo dashboard existem 10 e 11 (com socket) e 12 não voltou.
  const liveConversations = new Set([10, 11]);
  const reconnectTimers = new Set();

  const pruned = pruneIntentionalDisconnects(
    markers,
    (id) => liveConversations.has(id) || reconnectTimers.has(id)
  );

  assert.deepEqual(Array.from(pruned), [10, 11]);
});
