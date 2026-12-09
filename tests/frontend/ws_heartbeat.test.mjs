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
