// Testes da ingestão de mensagens (BipMessageIngest) e da integração com
// BipStateMerge. Executar com:
//   node --test tests/frontend/message_ingest.test.mjs
//
// Os blocos testados são extraídos de veja.html para manter uma única fonte
// de verdade: os testes executam a mesma função usada em produção.

import test from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { fileURLToPath } from 'node:url';
import { dirname, join } from 'node:path';
import vm from 'node:vm';

const here = dirname(fileURLToPath(import.meta.url));
const html = readFileSync(join(here, '..', '..', 'veja.html'), 'utf8');

const extract = (startMarker, endMarker) => {
  const start = html.indexOf(startMarker);
  const end = html.indexOf(endMarker);
  assert.ok(start >= 0 && end > start, `bloco ${startMarker} não encontrado em veja.html`);
  return html.slice(start, end);
};

const context = vm.createContext({ window: {} });
vm.runInContext(
  extract('// ==== BIP_STATE_MERGE_START ====', '// ==== BIP_STATE_MERGE_END ===='),
  context
);
vm.runInContext(
  extract('// ==== BIP_MESSAGE_INGEST_START ====', '// ==== BIP_MESSAGE_INGEST_END ===='),
  context
);

const { mergeMessageLists, mergeConversationList, mergeGroups } =
  context.window.BipStateMerge;
const { planIncomingMessage, planOrphanDrain } = context.window.BipMessageIngest;

const stateOf = (overrides = {}) => ({
  conversations: [],
  groups: [],
  processedIds: new Set(),
  orphans: new Map(),
  ...overrides,
});

const conversation = (id, messages = []) => ({ id, messages });
const channel = (id, conversationId, messages = []) => ({ id, conversationId, messages });
const group = (id, channels = []) => ({ id, channels });
const ids = (messages) => Array.from(messages, (m) => m.id);

test('35. WebSocket e depois Socket.IO (mesmo id) não duplicam', () => {
  const message = { id: 10, content: 'oi', createdAt: '2026-01-01T00:00:10Z' };
  const first = planIncomingMessage(
    stateOf({ conversations: [conversation(1)] }),
    message,
    1
  );
  assert.equal(first.action, 'inserted');
  assert.deepEqual(ids(first.conversations[0].messages), [10]);

  const second = planIncomingMessage(first, message, 1);
  assert.equal(second.action, 'duplicate');
  assert.equal(second.conversations, first.conversations);
  assert.deepEqual(ids(second.conversations[0].messages), [10]);
});

test('36. Socket.IO e depois WebSocket (mesmo id) não duplicam', () => {
  const message = { id: 11, clientRequestId: 'r11' };
  const first = planIncomingMessage(
    stateOf({ conversations: [conversation(1)] }),
    message,
    1
  );
  const second = planIncomingMessage(first, { ...message }, 1);
  assert.equal(second.action, 'duplicate');
  assert.equal(second.conversations[0].messages.length, 1);
});

test('37. marcador em processedIds sem mensagem no estado não bloqueia', () => {
  const state = stateOf({
    conversations: [conversation(1)],
    processedIds: new Set([12]),
  });
  const plan = planIncomingMessage(state, { id: 12, content: 'recuperada' }, 1);

  assert.equal(plan.action, 'inserted');
  assert.equal(plan.staleMarkerRemoved, 12);
  assert.deepEqual(ids(plan.conversations[0].messages), [12]);
  // Remarcada somente depois da inserção.
  assert.equal(plan.processedIds.has(12), true);
});

test('38. mensagem sem destino é bufferizada sem ser marcada como processada', () => {
  const plan = planIncomingMessage(stateOf(), { id: 13, content: 'órfã' }, 99);

  assert.equal(plan.action, 'orphaned');
  assert.equal(plan.processedIds.has(13), false);
  assert.equal(plan.orphans.get(99).length, 1);
  assert.equal(plan.conversations.length, 0);
});

test('39. órfã é drenada quando o destino é carregado e só então marcada', () => {
  const orphaned = planIncomingMessage(stateOf(), { id: 14, content: 'órfã' }, 7);
  const withConversation = { ...orphaned, conversations: [conversation(7)] };
  const drained = planOrphanDrain(withConversation, 7);

  assert.deepEqual(ids(drained.conversations[0].messages), [14]);
  assert.equal(drained.processedIds.has(14), true);
  assert.equal(drained.orphans.has(7), false);
  assert.deepEqual(ids(drained.drained), [14]);
});

test('40. duplicata recebida também drena órfãs pendentes do mesmo destino', () => {
  const state = stateOf({
    conversations: [conversation(1, [{ id: 20 }])],
    processedIds: new Set([20]),
    orphans: new Map([[1, [{ id: 21, content: 'órfã' }]]]),
  });
  const plan = planIncomingMessage(state, { id: 20 }, 1);

  assert.equal(plan.action, 'duplicate');
  assert.deepEqual(ids(plan.drained), [21]);
  assert.deepEqual(ids(plan.conversations[0].messages), [20, 21]);
  assert.equal(plan.processedIds.has(21), true);
  assert.equal(plan.orphans.has(1), false);
});

test('41. drenagem repetida é idempotente', () => {
  const orphaned = planIncomingMessage(stateOf(), { id: 15 }, 8);
  const withConversation = { ...orphaned, conversations: [conversation(8)] };
  const once = planOrphanDrain(withConversation, 8);
  const twice = planOrphanDrain(once, 8);

  assert.equal(twice.conversations, once.conversations);
  assert.equal(twice.processedIds, once.processedIds);
  assert.equal(twice.orphans, once.orphans);
  assert.equal(twice.drained.length, 0);
});

test('42. órfã pendente (sem id) é inserida sem marcar processedIds', () => {
  const orphaned = planIncomingMessage(
    stateOf(),
    { clientRequestId: 'req-9', status: 'pending' },
    9
  );
  const withConversation = { ...orphaned, conversations: [conversation(9)] };
  const drained = planOrphanDrain(withConversation, 9);

  assert.equal(drained.conversations[0].messages.length, 1);
  assert.equal(drained.conversations[0].messages[0].clientRequestId, 'req-9');
  assert.equal(drained.processedIds.size, 0);
});

test('43. mensagem recebida durante o GET REST é preservada', () => {
  const restSnapshot = [{ id: 30, createdAt: '2026-01-01T00:00:30Z' }];
  let state = stateOf({ conversations: [conversation(1, restSnapshot)] });

  // WS chega enquanto o GET está em andamento.
  state = planIncomingMessage(
    state,
    { id: 31, createdAt: '2026-01-01T00:00:31Z' },
    1
  );
  // Resposta REST (snapshot anterior) é mesclada, não substituída.
  const merged = mergeMessageLists(state.conversations[0].messages, restSnapshot);

  assert.deepEqual(ids(merged), [30, 31]);
});

test('44. reentrega após reconexão não perde nem duplica', () => {
  const message = { id: 40, createdAt: '2026-01-01T00:00:40Z' };
  const first = planIncomingMessage(
    stateOf({ conversations: [conversation(1)] }),
    message,
    1
  );
  const reconnected = planIncomingMessage(first, { ...message }, 1);

  assert.equal(reconnected.action, 'duplicate');
  assert.deepEqual(ids(reconnected.conversations[0].messages), [40]);
  assert.equal(reconnected.processedIds.has(40), true);
});

test('45. pendente + confirmação com clientRequestId reconcilia no merge', () => {
  const pending = { clientRequestId: 'req-5', content: 'oi', status: 'pending' };
  const confirmed = { id: 50, clientRequestId: 'req-5', content: 'oi' };
  const merged = mergeMessageLists([pending], [confirmed]);

  assert.equal(merged.length, 1);
  assert.equal(merged[0].id, 50);
  assert.equal(merged[0].status, undefined);

  // Limitação documentada: o histórico REST não carrega clientRequestId
  // (MessageRead do backend), então não reconcilia a pendente.
  const fromHistory = mergeMessageLists([pending], [{ id: 51, content: 'oi' }]);
  assert.equal(fromHistory.length, 2);
});

test('46. identidades id, clientRequestId e localId são respeitadas', () => {
  const byLocalId = planIncomingMessage(
    stateOf({ conversations: [conversation(1, [{ localId: 'L1' }])] }),
    { id: 60, localId: 'L1' },
    1
  );
  assert.equal(byLocalId.action, 'duplicate');
  assert.equal(byLocalId.conversations[0].messages.length, 1);

  const byRequestId = planIncomingMessage(
    stateOf({ conversations: [conversation(2, [{ clientRequestId: 'r2' }])] }),
    { id: 61, clientRequestId: 'r2' },
    2
  );
  assert.equal(byRequestId.action, 'duplicate');
  assert.equal(byRequestId.conversations[0].messages.length, 1);
});

test('47. recarga de canais preserva mensagens e metadados e remove ausentes', () => {
  const currentGroup = group(5, [
    channel(11, 55, [{ id: 1 }]),
    channel(12, 56, [{ id: 2 }]),
  ]);
  const formatted = [
    { id: 11, name: 'geral-renomeado', conversationId: 55, messages: [] },
  ];
  const merged = mergeGroups(
    [currentGroup],
    [{ id: 5, channels: formatted, channelsLoaded: true }],
    { removeMissing: true }
  )[0];

  assert.equal(merged.channels.length, 1);
  assert.equal(merged.channels[0].name, 'geral-renomeado');
  assert.deepEqual(ids(merged.channels[0].messages), [1]);
  assert.equal(merged.channelsLoaded, true);
});

test('48. recriar conversa existente preserva histórico e unreadCount', () => {
  const previous = [
    {
      id: 1,
      unreadCount: 4,
      messages: [{ id: 1 }, { id: 2 }],
      participant: { id: 9, displayName: 'Ana' },
    },
  ];
  const formatted = {
    id: 1,
    unreadCount: 0,
    messages: [],
    participant: { id: 9, status: 'offline' },
  };
  const result = mergeConversationList(previous, [formatted], {
    preserveUnreadCount: true,
  });

  assert.equal(result.length, 1);
  assert.equal(result[0].unreadCount, 4);
  assert.deepEqual(ids(result[0].messages), [1, 2]);
  assert.equal(result[0].participant.displayName, 'Ana');
  assert.equal(result[0].participant.status, 'offline');
});
