// Testes da preservação de scroll nas conversas (BipConversationScroll).
// Executar com:
//   node --test tests/frontend/conversation_scroll.test.mjs

import test from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { fileURLToPath } from 'node:url';
import { dirname, join } from 'node:path';
import vm from 'node:vm';

const here = dirname(fileURLToPath(import.meta.url));
const html = readFileSync(join(here, '..', '..', 'veja.html'), 'utf8');

const START = '// ==== BIP_CONVERSATION_SCROLL_START ====';
const END = '// ==== BIP_CONVERSATION_SCROLL_END ====';
const start = html.indexOf(START);
const end = html.indexOf(END);
assert.ok(start >= 0 && end > start, 'bloco BIP_CONVERSATION_SCROLL não encontrado em veja.html');

const createArea = ({
  conversationId = null,
  scrollTop = 0,
  scrollHeight = 1000,
  clientHeight = 400,
} = {}) => ({
  dataset: conversationId === null ? {} : { conversationId: String(conversationId) },
  scrollTop,
  scrollHeight,
  clientHeight,
});

const fakeDocument = {
  area: null,
  getElementById(id) {
    return id === 'messages-scroll-area' ? this.area : null;
  },
};

const context = vm.createContext({ window: {}, document: fakeDocument });
vm.runInContext(html.slice(start, end), context, { filename: 'veja.html#BipConversationScroll' });
const { planRestore, capture, restore } = context.window.BipConversationScroll;

test('1. conversa nova abre no fim', () => {
  const plan = planRestore({ previous: null, nextConversationId: 7 });
  assert.equal(plan.action, 'bottom');
});

test('2. troca de conversa abre no fim', () => {
  const plan = planRestore({
    previous: { conversationId: 5, scrollTop: 200, scrollHeight: 2000, clientHeight: 400 },
    nextConversationId: 7,
  });
  assert.equal(plan.action, 'bottom');
});

test('3. mesma conversa perto do fim acompanha novas mensagens', () => {
  const plan = planRestore({
    previous: { conversationId: 5, scrollTop: 1560, scrollHeight: 2000, clientHeight: 400 },
    nextConversationId: 5,
  });
  assert.equal(plan.action, 'bottom');
});

test('4. mesma conversa lendo antigas preserva a posição', () => {
  const plan = planRestore({
    previous: { conversationId: 5, scrollTop: 300, scrollHeight: 2000, clientHeight: 400 },
    nextConversationId: 5,
  });
  assert.equal(plan.action, 'restore');
  assert.equal(plan.top, 300);
});

test('5. sem conversa de destino não age', () => {
  const plan = planRestore({ previous: null, nextConversationId: null });
  assert.equal(plan.action, 'none');
});

test('6. conversa vazia (sem overflow) abre no fim', () => {
  const plan = planRestore({
    previous: { conversationId: 5, scrollTop: 0, scrollHeight: 300, clientHeight: 400 },
    nextConversationId: 5,
  });
  assert.equal(plan.action, 'bottom');
});

test('7. posição é limitada ao máximo permitido', () => {
  const plan = planRestore({
    previous: { conversationId: 5, scrollTop: 9999, scrollHeight: 1000, clientHeight: 400 },
    nextConversationId: 5,
  });
  // 9999 > maxTop (600), logo está no fim.
  assert.equal(plan.action, 'bottom');

  const mid = planRestore({
    previous: { conversationId: 5, scrollTop: 400, scrollHeight: 900, clientHeight: 400 },
    nextConversationId: 5,
  });
  assert.equal(mid.action, 'restore');
  assert.equal(mid.top, 400);
});

test('8. capture lê conversa e métricas do elemento atual', () => {
  fakeDocument.area = createArea({
    conversationId: 5,
    scrollTop: 120,
    scrollHeight: 800,
    clientHeight: 300,
  });
  const captured = capture();
  assert.equal(captured.conversationId, '5');
  assert.equal(captured.scrollTop, 120);
  assert.equal(captured.scrollHeight, 800);
  assert.equal(captured.clientHeight, 300);
});

test('9. restore aplica bottom quando perto do fim', () => {
  fakeDocument.area = createArea({
    conversationId: 5,
    scrollTop: 0,
    scrollHeight: 1200,
    clientHeight: 400,
  });
  const plan = restore({
    conversationId: 5,
    scrollTop: 750,
    scrollHeight: 1000,
    clientHeight: 400,
  });
  assert.equal(plan.action, 'bottom');
  assert.equal(fakeDocument.area.scrollTop, 1200);
});

test('10. restore devolve a posição de leitura quando longe do fim', () => {
  fakeDocument.area = createArea({
    conversationId: 5,
    scrollTop: 0,
    scrollHeight: 2000,
    clientHeight: 400,
  });
  const plan = restore({
    conversationId: 5,
    scrollTop: 350,
    scrollHeight: 1800,
    clientHeight: 400,
  });
  assert.equal(plan.action, 'restore');
  assert.equal(fakeDocument.area.scrollTop, 350);
});

test('11. sem elemento não há captura nem ação', () => {
  fakeDocument.area = null;
  assert.equal(capture(), null);
  const plan = restore({ conversationId: 5, scrollTop: 10, scrollHeight: 100, clientHeight: 50 });
  assert.equal(plan.action, 'none');
});

test('12. nenhum setTimeout arbitrário posiciona o scroll', () => {
  assert.equal(html.includes('setTimeout(() => this.scrollMessagesToBottom'), false);
});
