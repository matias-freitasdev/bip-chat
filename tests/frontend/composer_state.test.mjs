// Testes da preservação do compositor entre renderizações (BipComposerState).
// Executar com:
//   node --test tests/frontend/composer_state.test.mjs
//
// O bloco testado é extraído de veja.html (mesma lógica de produção) e roda
// em um contexto vm com um DOM falso mínimo, sem disparar eventos reais.

import test from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { fileURLToPath } from 'node:url';
import { dirname, join } from 'node:path';
import vm from 'node:vm';

const here = dirname(fileURLToPath(import.meta.url));
const html = readFileSync(join(here, '..', '..', 'veja.html'), 'utf8');

const START = '// ==== BIP_COMPOSER_STATE_START ====';
const END = '// ==== BIP_COMPOSER_STATE_END ====';
const start = html.indexOf(START);
const end = html.indexOf(END);
assert.ok(start >= 0 && end > start, 'bloco BIP_COMPOSER_STATE não encontrado em veja.html');

const createInput = ({
  id,
  value = '',
  composerKey = null,
  sending = false,
} = {}) => {
  const input = {
    id,
    value,
    dataset: {},
    selectionStart: value.length,
    selectionEnd: value.length,
    selectionDirection: 'none',
    focusCalls: 0,
    selectionCalls: [],
    dispatched: [],
    isConnected: true,
    focus(options) {
      this.focusCalls += 1;
      this.focusOptions = options;
      fakeDocument.activeElement = this;
    },
    setSelectionRange(startPosition, endPosition, direction) {
      this.selectionCalls.push({ start: startPosition, end: endPosition, direction });
      this.selectionStart = startPosition;
      this.selectionEnd = endPosition;
      this.selectionDirection = direction;
    },
    dispatchEvent(event) {
      this.dispatched.push(event);
      return true;
    },
  };
  if (composerKey !== null) input.dataset.composerKey = composerKey;
  if (sending) input.dataset.sending = 'true';
  return input;
};

const fakeDocument = {
  activeElement: null,
  elements: {},
  getElementById(id) {
    return this.elements[id] || null;
  },
};

const context = vm.createContext({ window: {}, document: fakeDocument });
vm.runInContext(html.slice(start, end), context, {
  filename: 'veja.html#BipComposerState',
});

const { clampSelection, planElement, capture, planAll, restore, canRelease, release } =
  context.window.BipComposerState;

const reset = () => {
  fakeDocument.activeElement = null;
  fakeDocument.elements = {};
};

test('1. restaura valor, foco e seleção', () => {
  reset();
  const original = createInput({ id: 'chat-message-input', value: 'abc', composerKey: 'dm:1' });
  original.selectionStart = 1;
  original.selectionEnd = 2;
  original.selectionDirection = 'backward';
  fakeDocument.elements['chat-message-input'] = original;
  fakeDocument.activeElement = original;

  const captured = capture();

  const recreated = createInput({ id: 'chat-message-input', composerKey: 'dm:1' });
  fakeDocument.elements['chat-message-input'] = recreated;
  fakeDocument.activeElement = null;

  restore(planAll(captured));

  assert.equal(recreated.value, 'abc');
  assert.equal(recreated.focusCalls, 1);
  assert.deepEqual(recreated.selectionCalls, [
    { start: 1, end: 2, direction: 'backward' },
  ]);
  assert.equal(recreated.dispatched.length, 0, 'nenhum evento sintético');
});

test('2. cursor no meio do texto é preservado', () => {
  const planned = planElement(
    { composerKey: 'dm:1', value: 'abcdef', focused: true, selectionStart: 3, selectionEnd: 3, selectionDirection: 'none' },
    { exists: true, composerKey: 'dm:1' }
  );
  assert.equal(planned.selection.start, 3);
  assert.equal(planned.selection.end, 3);
});

test('3. seleção de trecho e selectionDirection', () => {
  const planned = planElement(
    { composerKey: 'dm:1', value: 'abcdef', focused: true, selectionStart: 1, selectionEnd: 4, selectionDirection: 'forward' },
    { exists: true, composerKey: 'dm:1' }
  );
  assert.equal(planned.selection.start, 1);
  assert.equal(planned.selection.end, 4);
  assert.equal(planned.selection.direction, 'forward');

  const fallback = planElement(
    { composerKey: 'dm:1', value: 'abc', focused: true, selectionStart: 0, selectionEnd: 1, selectionDirection: null },
    { exists: true, composerKey: 'dm:1' }
  );
  assert.equal(fallback.selection.direction, 'none');
});

test('4. sem foco: valor preservado, foco não restaurado', () => {
  reset();
  const original = createInput({ id: 'chat-message-input', value: 'rascunho', composerKey: 'dm:1' });
  fakeDocument.elements['chat-message-input'] = original;
  fakeDocument.activeElement = null;

  const captured = capture();
  const recreated = createInput({ id: 'chat-message-input', composerKey: 'dm:1' });
  fakeDocument.elements['chat-message-input'] = recreated;

  restore(planAll(captured));

  assert.equal(recreated.value, 'rascunho');
  assert.equal(recreated.focusCalls, 0);
  assert.equal(recreated.selectionCalls.length, 0);
});

test('5. troca de conversa não restaura rascunho nem foco', () => {
  reset();
  const original = createInput({ id: 'chat-message-input', value: 'dm 1', composerKey: 'dm:1' });
  fakeDocument.elements['chat-message-input'] = original;
  fakeDocument.activeElement = original;

  const captured = capture();
  const otherConversation = createInput({ id: 'chat-message-input', composerKey: 'dm:2' });
  fakeDocument.elements['chat-message-input'] = otherConversation;

  restore(planAll(captured));

  assert.equal(otherConversation.value, '');
  assert.equal(otherConversation.focusCalls, 0);
});

test('6. troca de canal não restaura rascunho nem foco', () => {
  reset();
  const original = createInput({ id: 'channel-message-input', value: 'canal 7', composerKey: 'channel:7' });
  fakeDocument.elements['channel-message-input'] = original;
  fakeDocument.activeElement = original;

  const captured = capture();
  const otherChannel = createInput({ id: 'channel-message-input', composerKey: 'channel:8' });
  fakeDocument.elements['channel-message-input'] = otherChannel;

  restore(planAll(captured));

  assert.equal(otherChannel.value, '');
  assert.equal(otherChannel.focusCalls, 0);
});

test('7. cobre input de DM e de canal na mesma renderização', () => {
  reset();
  const dm = createInput({ id: 'chat-message-input', value: 'dm draft', composerKey: 'dm:1' });
  const channel = createInput({ id: 'channel-message-input', value: 'canal draft', composerKey: 'channel:7' });
  fakeDocument.elements = {
    'chat-message-input': dm,
    'channel-message-input': channel,
  };
  fakeDocument.activeElement = channel;

  const captured = capture();

  const dmRecreated = createInput({ id: 'chat-message-input', composerKey: 'dm:1' });
  const channelRecreated = createInput({ id: 'channel-message-input', composerKey: 'channel:7' });
  fakeDocument.elements = {
    'chat-message-input': dmRecreated,
    'channel-message-input': channelRecreated,
  };
  fakeDocument.activeElement = null;

  restore(planAll(captured));

  assert.equal(dmRecreated.value, 'dm draft');
  assert.equal(dmRecreated.focusCalls, 0);
  assert.equal(channelRecreated.value, 'canal draft');
  assert.equal(channelRecreated.focusCalls, 1);
});

test('8. texto preservado exatamente, sem duplicação', () => {
  const planned = planElement(
    { composerKey: 'dm:1', value: 'oi', focused: true, selectionStart: 2, selectionEnd: 2, selectionDirection: 'none' },
    { exists: true, composerKey: 'dm:1' }
  );
  assert.equal(planned.value, 'oi');
  assert.notEqual(planned.value, 'oioi');
});

test('9. seleção maior que o valor é limitada', () => {
  const planned = planElement(
    { composerKey: 'dm:1', value: 'abc', focused: true, selectionStart: 10, selectionEnd: 20, selectionDirection: 'backward' },
    { exists: true, composerKey: 'dm:1' }
  );
  assert.equal(planned.selection.start, 3);
  assert.equal(planned.selection.end, 3);
  assert.equal(planned.selection.direction, 'backward');

  assert.equal(clampSelection('abc', -5), 0);
  assert.equal(clampSelection('abc', 99), 3);
  assert.equal(clampSelection('abc', 'x'), 3);
});

test('10. modal aberto: valor restaurado, foco não', () => {
  reset();
  const original = createInput({ id: 'chat-message-input', value: 'abc', composerKey: 'dm:1' });
  fakeDocument.elements['chat-message-input'] = original;
  fakeDocument.activeElement = original;

  const captured = capture();
  const recreated = createInput({ id: 'chat-message-input', composerKey: 'dm:1' });
  fakeDocument.elements['chat-message-input'] = recreated;

  restore(planAll(captured, { blockFocus: true }));

  assert.equal(recreated.value, 'abc');
  assert.equal(recreated.focusCalls, 0);
});

test('11. outro campo ativo: não rouba foco para o compositor', () => {
  reset();
  const composer = createInput({ id: 'chat-message-input', value: 'rascunho', composerKey: 'dm:1' });
  fakeDocument.elements['chat-message-input'] = composer;
  fakeDocument.activeElement = { id: 'friend-search-input' };

  const captured = capture();
  const recreated = createInput({ id: 'chat-message-input', composerKey: 'dm:1' });
  fakeDocument.elements['chat-message-input'] = recreated;

  restore(planAll(captured));

  assert.equal(recreated.value, 'rascunho');
  assert.equal(recreated.focusCalls, 0);
});

test('12. dataset.sending é preservado e removido quando ausente', () => {
  reset();
  const original = createInput({ id: 'chat-message-input', value: 'abc', composerKey: 'dm:1', sending: true });
  fakeDocument.elements['chat-message-input'] = original;
  fakeDocument.activeElement = original;

  const captured = capture();
  const recreated = createInput({ id: 'chat-message-input', composerKey: 'dm:1' });
  fakeDocument.elements['chat-message-input'] = recreated;

  restore(planAll(captured));
  assert.equal(recreated.dataset.sending, 'true');

  // Captura sem sending: a restauração não deixa guard preso.
  const plain = createInput({ id: 'chat-message-input', value: 'x', composerKey: 'dm:1' });
  fakeDocument.elements['chat-message-input'] = plain;
  const capturedPlain = capture();

  const target = createInput({ id: 'chat-message-input', composerKey: 'dm:1', sending: true });
  fakeDocument.elements['chat-message-input'] = target;
  restore(planAll(capturedPlain));
  assert.equal(target.dataset.sending, undefined);
});

test('13. elemento ausente após o render: no-op', () => {
  reset();
  const original = createInput({ id: 'chat-message-input', value: 'abc', composerKey: 'dm:1' });
  fakeDocument.elements['chat-message-input'] = original;
  fakeDocument.activeElement = original;

  const captured = capture();
  delete fakeDocument.elements['chat-message-input'];

  const planned = planAll(captured);
  assert.equal(Object.keys(planned).length, 0);
  assert.doesNotThrow(() => restore(planned));
});

test('14. integração: render durante envio assíncrono preserva texto e guard', () => {
  reset();
  const original = createInput({ id: 'chat-message-input', value: 'oi', composerKey: 'dm:1', sending: true });
  fakeDocument.elements['chat-message-input'] = original;
  fakeDocument.activeElement = original;

  const captured = capture();

  // "Render" durante o await: nó substituído, vazio e sem guard.
  const recreated = createInput({ id: 'chat-message-input', composerKey: 'dm:1' });
  fakeDocument.elements['chat-message-input'] = recreated;
  fakeDocument.activeElement = null;

  restore(planAll(captured));

  assert.equal(recreated.value, 'oi');
  assert.equal(recreated.dataset.sending, 'true');
  assert.equal(recreated.focusCalls, 1);

  // Handler de envio reconsulta por id e limpa o nó atual uma única vez.
  const release = (id, { clear = false } = {}) => {
    const element = fakeDocument.getElementById(id);
    if (!element) return;
    if (clear) element.value = '';
    delete element.dataset.sending;
  };
  release('chat-message-input', { clear: true });

  assert.equal(recreated.value, '');
  assert.equal(recreated.dataset.sending, undefined);
  // O nó antigo (destacado) não é afetado.
  assert.equal(original.value, 'oi');
});

test('15. envio da conversa A concluído com B aberta preserva o rascunho de B', () => {
  const current = createInput({
    id: 'chat-message-input',
    value: 'rascunho B',
    composerKey: 'dm:B',
    sending: true,
  });

  const applied = release(current, 'dm:A', { clear: true });

  assert.equal(applied, false);
  assert.equal(current.value, 'rascunho B');
  assert.equal(current.dataset.sending, 'true', 'guard de B não pode ser removido por A');
});

test('16. envio do canal A concluído com canal B aberto preserva o rascunho', () => {
  const current = createInput({
    id: 'channel-message-input',
    value: 'rascunho canal B',
    composerKey: 'channel:B',
    sending: true,
  });

  const applied = release(current, 'channel:A', { clear: true });

  assert.equal(applied, false);
  assert.equal(current.value, 'rascunho canal B');
  assert.equal(current.dataset.sending, 'true');
});

test('17. mesma chave: limpeza e liberação normais', () => {
  const current = createInput({
    id: 'chat-message-input',
    value: 'enviando',
    composerKey: 'dm:A',
    sending: true,
  });

  const applied = release(current, 'dm:A', { clear: true });

  assert.equal(applied, true);
  assert.equal(current.value, '');
  assert.equal(current.dataset.sending, undefined);
});

test('18. falha no envio de DM preserva o texto e libera sending', () => {
  const current = createInput({
    id: 'chat-message-input',
    value: 'texto para tentar de novo',
    composerKey: 'dm:A',
    sending: true,
  });

  const applied = release(current, 'dm:A');

  assert.equal(applied, true);
  assert.equal(current.value, 'texto para tentar de novo');
  assert.equal(current.dataset.sending, undefined);
});

test('19. falha no envio de canal preserva o texto e libera sending', () => {
  const current = createInput({
    id: 'channel-message-input',
    value: 'texto do canal',
    composerKey: 'channel:A',
    sending: true,
  });

  const applied = release(current, 'channel:A');

  assert.equal(applied, true);
  assert.equal(current.value, 'texto do canal');
  assert.equal(current.dataset.sending, undefined);
});

test('20. canRelease só bloqueia quando há chave esperada', () => {
  assert.equal(canRelease('dm:B', 'dm:A'), false);
  assert.equal(canRelease('dm:A', 'dm:A'), true);
  assert.equal(canRelease(undefined, null), true);
  assert.equal(canRelease('channel:A', null), true);
});
