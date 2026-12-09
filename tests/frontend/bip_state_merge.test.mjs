// Testes das funções puras de merge (window.BipStateMerge).
// Executar com: node --test tests/frontend/
//
// O código testado vive dentro de veja.html. Para manter uma única fonte de
// verdade, o bloco entre os marcadores BIP_STATE_MERGE_START/END é extraído
// do HTML e executado em um contexto vm com um window mínimo.

import test from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { fileURLToPath } from 'node:url';
import { dirname, join } from 'node:path';
import vm from 'node:vm';

const here = dirname(fileURLToPath(import.meta.url));
const htmlPath = join(here, '..', '..', 'veja.html');
const html = readFileSync(htmlPath, 'utf8');

const START = '// ==== BIP_STATE_MERGE_START ====';
const END = '// ==== BIP_STATE_MERGE_END ====';
const start = html.indexOf(START);
const end = html.indexOf(END);
assert.ok(
  start >= 0 && end > start,
  'bloco BIP_STATE_MERGE não encontrado em veja.html'
);

const context = vm.createContext({ window: {} });
vm.runInContext(html.slice(start, end), context, {
  filename: 'veja.html#BipStateMerge',
});

const { mergeMessageLists, mergeConversationList, mergeGroups, createRequestGate } =
  context.window.BipStateMerge;

const deepFreeze = (value) => {
  if (value && typeof value === 'object' && !Object.isFrozen(value)) {
    Object.values(value).forEach(deepFreeze);
    Object.freeze(value);
  }
  return value;
};

const snapshot = (value) => structuredClone(value);

test('1. merge preserva mensagens existentes', () => {
  const existing = [
    { id: 1, content: 'primeira' },
    { id: 2, content: 'segunda' },
  ];

  const result = mergeMessageLists(existing, []);

  assert.deepEqual(result, existing);
  assert.equal(result, existing, 'sem dados novos deve devolver a mesma referência');
});

test('2. merge de listas vazias não apaga histórico', () => {
  const messages = [{ id: 10, content: 'a' }];
  const conversations = [{ id: 1, messages }];
  const groups = [{ id: 5, channels: [{ id: 1, messages }] }];

  assert.deepEqual(mergeMessageLists(messages, undefined), messages);
  assert.equal(mergeMessageLists(messages, undefined), messages);
  assert.equal(mergeConversationList(conversations, []), conversations);
  assert.equal(mergeGroups(groups, []), groups);
  assert.equal(mergeConversationList([], []).length, 0);
  assert.equal(mergeGroups([], []).length, 0);
});

test('3. mensagens duplicadas são consolidadas', () => {
  const result = mergeMessageLists(
    [{ id: 7, content: 'antiga', status: 'sent' }],
    [
      { id: 7, content: 'nova' },
      { id: 7, content: 'mais nova', extra: true },
    ]
  );

  assert.equal(result.length, 1);
  assert.equal(result[0].id, 7);
  assert.equal(result[0].content, 'mais nova');
  assert.equal(result[0].extra, true);
  assert.equal(result[0].status, 'sent', 'campo ausente no incoming é preservado');
});

test('4. clientRequestId identifica mensagens pendentes', () => {
  const pending = {
    id: null,
    clientRequestId: 'req-1',
    content: 'olá',
    status: 'pending',
  };
  const result = mergeMessageLists([], [pending]);
  assert.equal(result.length, 1);
  assert.equal(result[0].clientRequestId, 'req-1');
  assert.equal(result[0].status, 'pending');

  // snake_case do backend identifica a mesma pendente.
  const snake = { id: null, client_request_id: 'req-1', content: 'olá' };
  const consolidated = mergeMessageLists(result, [snake]);
  assert.equal(consolidated.length, 1, 'camelCase e snake_case com mesmo valor não duplicam');

  // localId cobre mensagens otimistas sem id de servidor.
  const local = mergeMessageLists([], [{ localId: 'tmp-9', content: 'x' }]);
  assert.equal(local.length, 1);
  assert.equal(local[0].localId, 'tmp-9');
});

test('5. mensagem confirmada reconcilia com pendente sem duplicação', () => {
  const pending = {
    id: null,
    clientRequestId: 'req-2',
    content: 'oi',
    status: 'pending',
  };
  const confirmed = {
    id: 99,
    clientRequestId: 'req-2',
    content: 'oi',
    createdAt: '2026-12-08T10:00:00Z',
  };

  const result = mergeMessageLists([pending], [confirmed]);
  assert.equal(result.length, 1);
  assert.equal(result[0].id, 99);
  assert.equal(result[0].status, undefined, 'status pendente some ao confirmar');

  // Ordem inversa: a pendente não pode "desconfirmar" a mensagem.
  const reversed = mergeMessageLists([confirmed], [pending]);
  assert.equal(reversed.length, 1);
  assert.equal(reversed[0].id, 99);
  assert.equal(reversed[0].status, undefined);
});

test('6. ordenação estável', () => {
  const existing = [
    { id: 2, createdAt: '2026-01-01T00:00:02Z' },
    { id: 1, createdAt: '2026-01-01T00:00:01Z' },
  ];

  const result = mergeMessageLists(existing, [
    { id: 3, createdAt: '2026-01-01T00:00:03Z' },
  ]);
  assert.deepEqual(result.map((m) => m.id), [1, 2, 3]);

  // Mesmo timestamp: desempata por id numérico (ordem determinística).
  const tied = mergeMessageLists(
    [
      { id: 5, createdAt: '2026-01-01T00:00:05Z', content: 'id5' },
      { id: 6, createdAt: '2026-01-01T00:00:05Z', content: 'id6' },
    ],
    [{ id: 4, createdAt: '2026-01-01T00:00:05Z', content: 'id4' }]
  );
  assert.deepEqual(Array.from(tied, (m) => m.content), ['id4', 'id5', 'id6']);

  // Sem timestamp vai para o fim, preservando os demais.
  const noDate = mergeMessageLists(
    [{ id: 1, createdAt: '2026-01-01T00:00:01Z' }],
    [{ id: 2, content: 'pendente' }]
  );
  assert.deepEqual(noDate.map((m) => m.id), [1, 2]);
});

test('7. arrays e objetos originais não são modificados', () => {
  const existingMessages = deepFreeze([
    { id: 1, content: 'a', nested: { x: 1 } },
  ]);
  const incomingMessages = deepFreeze([
    { id: 1, content: 'b', nested: { y: 2 } },
    { id: 2, content: 'c' },
  ]);
  const existingConversations = deepFreeze([
    { id: 1, participant: { id: 9 }, messages: [{ id: 1 }] },
  ]);
  const incomingConversations = deepFreeze([
    { id: 1, participant: { status: 'offline' }, messages: [{ id: 2 }] },
  ]);
  const existingGroups = deepFreeze([
    { id: 5, channels: [{ id: 1, messages: [{ id: 1 }] }] },
  ]);
  const incomingGroups = deepFreeze([
    { id: 5, name: 'novo', channels: [{ id: 1, name: 'renomeado' }] },
  ]);

  const beforeMessages = snapshot(existingMessages);
  const beforeIncomingMessages = snapshot(incomingMessages);
  const beforeConversations = snapshot(existingConversations);
  const beforeIncomingConversations = snapshot(incomingConversations);
  const beforeGroups = snapshot(existingGroups);
  const beforeIncomingGroups = snapshot(incomingGroups);

  mergeMessageLists(existingMessages, incomingMessages);
  mergeConversationList(existingConversations, incomingConversations);
  mergeGroups(existingGroups, incomingGroups);

  assert.deepEqual(snapshot(existingMessages), beforeMessages);
  assert.deepEqual(snapshot(incomingMessages), beforeIncomingMessages);
  assert.deepEqual(snapshot(existingConversations), beforeConversations);
  assert.deepEqual(snapshot(incomingConversations), beforeIncomingConversations);
  assert.deepEqual(snapshot(existingGroups), beforeGroups);
  assert.deepEqual(snapshot(incomingGroups), beforeIncomingGroups);
});

test('8. mesma referência lógica quando não há mudanças', () => {
  const messages = [{ id: 1, content: 'a' }];
  assert.equal(
    mergeMessageLists(messages, [{ id: 1, content: 'a' }]),
    messages
  );

  const conversations = [{ id: 1, participant: { id: 9 }, messages }];
  assert.equal(
    mergeConversationList(conversations, [
      { id: 1, participant: { id: 9 }, messages: [] },
    ]),
    conversations
  );

  const groups = [
    { id: 5, name: 'G', channels: [{ id: 1, messages }], channelsLoaded: true },
  ];
  assert.equal(
    mergeGroups(groups, [{ id: 5, name: 'G', channels: [] }]),
    groups
  );
});

test('9. conversas e grupos preservam seus metadados', () => {
  const previousConversations = [
    {
      id: 1,
      participant: { id: 9, displayName: 'Ana' },
      unreadCount: 3,
      lastActivity: '2026-01-01T00:00:00Z',
      messages: [{ id: 100, content: 'histórico' }],
    },
  ];
  const nextConversations = [
    {
      id: 1,
      participant: { id: 9, status: 'offline' },
      lastActivity: '2026-01-02T00:00:00Z',
    },
  ];

  const conversations = mergeConversationList(previousConversations, nextConversations);
  assert.equal(conversations.length, 1);
  assert.equal(conversations[0].participant.displayName, 'Ana');
  assert.equal(conversations[0].participant.status, 'offline');
  assert.equal(conversations[0].unreadCount, 3, 'campo ausente no incoming é preservado');
  assert.equal(conversations[0].lastActivity, '2026-01-02T00:00:00Z');
  assert.deepEqual(conversations[0].messages, [{ id: 100, content: 'histórico' }]);

  const previousGroups = [
    {
      id: 5,
      name: 'Antigo',
      members: [{ id: 1, displayName: 'Ana' }],
      channels: [
        { id: 11, name: 'geral', conversationId: 55, messages: [{ id: 1 }] },
      ],
      channelsLoaded: true,
    },
  ];
  const nextGroups = [
    {
      id: 5,
      name: 'Novo',
      members: [{ id: 2, displayName: 'Bia' }],
      channels: [{ id: 11, name: 'geral-renomeado' }],
    },
  ];

  const groups = mergeGroups(previousGroups, nextGroups);
  assert.equal(groups[0].name, 'Novo');
  assert.deepEqual(groups[0].members, [{ id: 2, displayName: 'Bia' }]);
  assert.equal(groups[0].channelsLoaded, true);
  assert.equal(groups[0].channels[0].name, 'geral-renomeado');
  assert.equal(groups[0].channels[0].conversationId, 55, 'conversationId nunca é perdido');
  assert.deepEqual(groups[0].channels[0].messages, [{ id: 1 }]);
});

test('10. canais e mensagens são preservados quando não existem dados novos', () => {
  const groups = [
    {
      id: 5,
      name: 'Grupo',
      channels: [
        {
          id: 11,
          conversationId: 55,
          messages: [{ id: 1 }, { id: 2 }],
        },
      ],
      channelsLoaded: true,
    },
  ];

  const result = mergeGroups(groups, [{ id: 5, name: 'Grupo renomeado', channels: [] }]);
  assert.equal(result[0].name, 'Grupo renomeado');
  assert.equal(result[0].channels.length, 1);
  assert.equal(result[0].channels[0].messages.length, 2);
  assert.equal(result[0].channelsLoaded, true);

  const conversations = [
    { id: 1, messages: [{ id: 10 }], participant: { id: 9 } },
  ];
  const mergedConversations = mergeConversationList(conversations, [
    { id: 1, participant: { id: 9, status: 'online' } },
  ]);
  assert.deepEqual(mergedConversations[0].messages, [{ id: 10 }]);
});

test('11. remoção de itens ausentes só ocorre com opção explícita', () => {
  const conversations = [
    { id: 1, messages: [{ id: 1 }] },
    { id: 2, messages: [{ id: 2 }] },
  ];

  const preserved = mergeConversationList(conversations, [{ id: 1 }]);
  assert.deepEqual(preserved.map((c) => c.id), [1, 2]);

  const removed = mergeConversationList(conversations, [{ id: 1 }], {
    removeMissing: true,
  });
  assert.deepEqual(removed.map((c) => c.id), [1]);
  assert.deepEqual(removed[0].messages, [{ id: 1 }]);

  const groups = [{ id: 5 }, { id: 6 }];
  assert.deepEqual(
    Array.from(mergeGroups(groups, [{ id: 5 }], { removeMissing: true }), (g) => g.id),
    [5]
  );
  assert.deepEqual(
    Array.from(mergeGroups(groups, [{ id: 5 }]), (g) => g.id),
    [5, 6]
  );
});

test('12. itens novos são adicionados sem perder os existentes', () => {
  const conversations = [{ id: 1, messages: [{ id: 1 }] }];
  const result = mergeConversationList(conversations, [
    { id: 2, messages: [{ id: 2 }] },
  ]);

  assert.deepEqual(Array.from(result, (c) => c.id), [2, 1]);
  assert.deepEqual(result[1].messages, [{ id: 1 }]);
});

const identityKeys = (messages) =>
  messages.flatMap((m) => {
    const requestId = m.clientRequestId ?? m.client_request_id;
    return [
      m.id !== null && m.id !== undefined ? `id:${m.id}` : null,
      requestId !== null && requestId !== undefined ? `req:${requestId}` : null,
      m.localId !== null && m.localId !== undefined ? `local:${m.localId}` : null,
    ].filter(Boolean);
  });

const assertUniqueIdentities = (messages) => {
  const keys = identityKeys(messages);
  assert.deepEqual(
    Array.from(new Set(keys)),
    keys,
    'cada chave de identidade deve pertencer a um único registro'
  );
};

test('13. ponte entre identidades existentes consolida em uma única mensagem', () => {
  const confirmed = { id: 99, content: 'confirmada' };
  const pending = { clientRequestId: 'abc', content: 'pendente' };
  const incoming = { id: 99, clientRequestId: 'abc', content: 'final' };

  const result = mergeMessageLists([confirmed, pending], [incoming]);

  assert.equal(result.length, 1, 'não pode restar identidade duplicada');
  assert.equal(result[0].id, 99);
  assert.equal(result[0].clientRequestId, 'abc');
  assert.equal(result[0].content, 'final');
  const keys = identityKeys(result);
  assert.deepEqual(Array.from(new Set(keys)), keys, 'chaves não podem se repetir');
});

test('14. ponte com a ordem das identidades invertida também consolida', () => {
  const pending = { clientRequestId: 'abc', content: 'pendente' };
  const confirmed = { id: 99, content: 'confirmada' };
  // Ordem das propriedades do incoming também invertida.
  const incoming = { clientRequestId: 'abc', id: 99, content: 'final' };

  const result = mergeMessageLists([pending, confirmed], [incoming]);

  assert.equal(result.length, 1, 'não pode restar identidade duplicada');
  assert.equal(result[0].id, 99);
  assert.equal(result[0].clientRequestId, 'abc');
  const keys = identityKeys(result);
  assert.deepEqual(Array.from(new Set(keys)), keys, 'chaves não podem se repetir');
});

test('15. duas mensagens antigas com o mesmo ID são consolidadas', () => {
  const result = mergeMessageLists(
    [
      { id: 1, content: 'antiga-1' },
      { id: 1, content: 'antiga-2' },
    ],
    [{ id: 1, content: 'nova' }]
  );

  assert.equal(result.length, 1);
  assert.equal(result[0].content, 'nova');
  assertUniqueIdentities(result);
});

test('16. cadeia de identidades A-B e B-C é consolidada', () => {
  // A-B compartilham 'a'; B-C compartilham 'L'; o incoming toca apenas A.
  const a = { id: 1, clientRequestId: 'a', content: 'A' };
  const b = { clientRequestId: 'a', localId: 'L', content: 'B' };
  const c = { localId: 'L', content: 'C' };

  const result = mergeMessageLists([a, b, c], [{ id: 1, content: 'final' }]);

  assert.equal(result.length, 1);
  assert.equal(result[0].id, 1);
  assert.equal(result[0].clientRequestId, 'a');
  assert.equal(result[0].localId, 'L');
  assert.equal(result[0].content, 'final');
  assertUniqueIdentities(result);
});

test('17. consolidação envolvendo id, clientRequestId e localId', () => {
  const result = mergeMessageLists(
    [{ id: 5 }, { clientRequestId: 'r' }, { localId: 'L' }],
    [{ id: 5, clientRequestId: 'r', localId: 'L', content: 'x' }]
  );

  assert.equal(result.length, 1);
  assert.equal(result[0].id, 5);
  assert.equal(result[0].clientRequestId, 'r');
  assert.equal(result[0].localId, 'L');
  assert.equal(result[0].content, 'x');
  assertUniqueIdentities(result);
});

test('18. incoming repetido não cria duplicatas e o merge é idempotente', () => {
  const incoming = { id: 7, clientRequestId: 'r7', content: 'final' };
  const once = mergeMessageLists(
    [{ id: 7 }, { clientRequestId: 'r7' }],
    [incoming, incoming]
  );

  assert.equal(once.length, 1);
  assertUniqueIdentities(once);

  // Executar o mesmo merge novamente não altera nada.
  const twice = mergeMessageLists(once, [incoming]);
  assert.equal(twice, once, 'merge idempotente deve devolver a mesma referência');
  assertUniqueIdentities(twice);
});

test('19. duplicatas preexistentes são eliminadas mesmo quando o incoming não conecta todas', () => {
  const state = [
    { id: 1, content: 'A' },
    { clientRequestId: 'x', content: 'B' },
    { id: 2, clientRequestId: 'x', content: 'C' },
  ];

  const result = mergeMessageLists(state, [{ id: 1, content: 'A2' }]);

  assert.equal(result.length, 2);
  assert.equal(result[0].content, 'A2');
  const consolidated = result.find((m) => m.clientRequestId === 'x');
  assert.equal(consolidated.id, 2);
  assert.equal(consolidated.content, 'C');
  assertUniqueIdentities(result);

  // Idempotência também neste cenário.
  assert.equal(mergeMessageLists(result, [{ id: 1, content: 'A2' }]), result);
});

test('20. nenhuma chave de identidade aparece em mais de um registro após o merge', () => {
  const results = [
    mergeMessageLists(
      [{ id: 99 }, { clientRequestId: 'abc' }],
      [{ id: 99, clientRequestId: 'abc' }]
    ),
    mergeMessageLists(
      [{ clientRequestId: 'abc' }, { id: 99 }],
      [{ clientRequestId: 'abc', id: 99 }]
    ),
    mergeMessageLists(
      [
        { id: 1, clientRequestId: 'a' },
        { clientRequestId: 'a', localId: 'L' },
        { localId: 'L' },
      ],
      [{ id: 1 }]
    ),
    mergeMessageLists(
      [{ id: 1 }, { clientRequestId: 'x' }, { id: 2, clientRequestId: 'x' }],
      [{ id: 1 }]
    ),
    mergeMessageLists([], [{ clientRequestId: 'sem-id' }, { localId: 'sem-id-2' }]),
  ];

  results.forEach(assertUniqueIdentities);
});

test('21. preserveUnreadCount mantém o contador local quando incoming traz 0', () => {
  const previous = [{ id: 1, unreadCount: 3, messages: [{ id: 10 }] }];

  const zero = mergeConversationList(previous, [{ id: 1, unreadCount: 0 }], {
    preserveUnreadCount: true,
  });
  assert.equal(zero[0].unreadCount, 3);
  assert.deepEqual(zero[0].messages, [{ id: 10 }]);

  const invalid = mergeConversationList(previous, [{ id: 1, unreadCount: -1 }], {
    preserveUnreadCount: true,
  });
  assert.equal(invalid[0].unreadCount, 3);

  const nonNumeric = mergeConversationList(previous, [{ id: 1, unreadCount: 'x' }], {
    preserveUnreadCount: true,
  });
  assert.equal(nonNumeric[0].unreadCount, 3);
});

test('22. preserveUnreadCount aceita contagem positiva do incoming', () => {
  const previous = [{ id: 1, unreadCount: 3 }];
  const result = mergeConversationList(previous, [{ id: 1, unreadCount: 5 }], {
    preserveUnreadCount: true,
  });
  assert.equal(result[0].unreadCount, 5);
});

test('23. sem preserveUnreadCount o comportamento atual é mantido', () => {
  const previous = [{ id: 1, unreadCount: 3 }];
  const result = mergeConversationList(previous, [{ id: 1, unreadCount: 0 }]);
  assert.equal(result[0].unreadCount, 0);
});

test('24. integração do dashboard preserva mensagens de DMs e canais', () => {
  const previous = {
    conversations: [
      {
        id: 1,
        participant: { id: 9, displayName: 'Ana' },
        unreadCount: 2,
        messages: [{ id: 100 }, { id: 101 }],
      },
    ],
    groups: [
      {
        id: 5,
        name: 'Grupo',
        channelsLoaded: true,
        channels: [
          { id: 11, conversationId: 55, name: 'geral', messages: [{ id: 200 }] },
        ],
      },
    ],
  };
  const dashboard = {
    conversations: [
      {
        id: 1,
        participant: { id: 9, status: 'offline' },
        unreadCount: 0,
        messages: [],
      },
    ],
    groups: [{ id: 5, name: 'Grupo renomeado', channels: [] }],
  };

  const conversations = mergeConversationList(
    previous.conversations,
    dashboard.conversations,
    { removeMissing: true, preserveUnreadCount: true }
  );
  const groups = mergeGroups(previous.groups, dashboard.groups, {
    removeMissing: true,
  });

  assert.equal(conversations.length, 1);
  assert.equal(conversations[0].unreadCount, 2);
  assert.deepEqual(conversations[0].messages, [{ id: 100 }, { id: 101 }]);
  assert.equal(conversations[0].participant.displayName, 'Ana');
  assert.equal(conversations[0].participant.status, 'offline');

  assert.equal(groups.length, 1);
  assert.equal(groups[0].name, 'Grupo renomeado');
  assert.equal(groups[0].channelsLoaded, true);
  assert.deepEqual(groups[0].channels[0].messages, [{ id: 200 }]);
});

test('25. resposta autoritativa remove ausentes e mantém histórico dos presentes', () => {
  const conversations = mergeConversationList(
    [
      { id: 1, messages: [{ id: 1 }] },
      { id: 2, messages: [{ id: 2 }] },
    ],
    [{ id: 1 }],
    { removeMissing: true }
  );
  assert.deepEqual(Array.from(conversations, (c) => c.id), [1]);
  assert.deepEqual(conversations[0].messages, [{ id: 1 }]);

  const groups = mergeGroups(
    [
      { id: 5, channels: [{ id: 1, messages: [{ id: 1 }] }] },
      { id: 6, channels: [] },
    ],
    [{ id: 5 }],
    { removeMissing: true }
  );
  assert.deepEqual(Array.from(groups, (g) => g.id), [5]);
  assert.deepEqual(groups[0].channels[0].messages, [{ id: 1 }]);
});

test('26. resposta vazia não remove itens nem apaga histórico', () => {
  const conversations = [{ id: 1, messages: [{ id: 1 }] }];
  assert.equal(
    mergeConversationList(conversations, [], { removeMissing: true }),
    conversations
  );

  const groups = [{ id: 5, channels: [{ id: 1, messages: [{ id: 1 }] }] }];
  assert.equal(mergeGroups(groups, [], { removeMissing: true }), groups);
});

test('27. channelsLoaded é preservado no merge de grupo sem dados de canal', () => {
  const previous = [
    {
      id: 5,
      channelsLoaded: true,
      channels: [{ id: 11, conversationId: 55, messages: [{ id: 1 }] }],
    },
  ];
  const result = mergeGroups(previous, [{ id: 5, name: 'G2', channels: [] }]);

  assert.equal(result[0].channelsLoaded, true);
  assert.equal(result[0].channels[0].messages.length, 1);
  assert.equal(result[0].channels[0].conversationId, 55);
});

test('28. duas requisições simultâneas para a mesma conversa preservam ambas as respostas', () => {
  const gate = createRequestGate();
  const key = 'dm:1';

  const first = gate.begin(key);
  let conversations = [
    { id: 1, messages: [{ id: 1, createdAt: '2026-01-01T00:00:01Z' }] },
  ];
  const second = gate.begin(key);

  const applyResponse = (formatted) => {
    conversations = conversations.map((c) =>
      c.id === 1
        ? { ...c, messages: mergeMessageLists(c.messages, formatted) }
        : c
    );
  };

  // As duas respostas chegam; nenhuma é descartada.
  applyResponse([
    { id: 1, createdAt: '2026-01-01T00:00:01Z' },
    { id: 2, createdAt: '2026-01-01T00:00:02Z' },
  ]);
  applyResponse([{ id: 3, createdAt: '2026-01-01T00:00:03Z' }]);

  assert.deepEqual(
    Array.from(conversations[0].messages, (m) => m.id),
    [1, 2, 3]
  );
  // Apenas o gate de efeitos secundários conhece a requisição mais recente.
  assert.equal(gate.isCurrent(key, first), false);
  assert.equal(gate.isCurrent(key, second), true);
});

test('29. respostas fora de ordem não perdem mensagens', () => {
  const gate = createRequestGate();
  const key = 'dm:1';
  const older = gate.begin(key);
  const newer = gate.begin(key);

  const olderResponse = [{ id: 1, createdAt: '2026-01-01T00:00:01Z' }];
  const newerResponse = [{ id: 2, createdAt: '2026-01-01T00:00:02Z' }];

  const newerFirst = mergeMessageLists(
    mergeMessageLists([], newerResponse),
    olderResponse
  );
  const olderFirst = mergeMessageLists(
    mergeMessageLists([], olderResponse),
    newerResponse
  );

  assert.deepEqual(Array.from(newerFirst, (m) => m.id), [1, 2]);
  assert.deepEqual(Array.from(olderFirst, (m) => m.id), [1, 2]);
  assert.equal(gate.isCurrent(key, older), false);
  assert.equal(gate.isCurrent(key, newer), true);
});

test('30. mensagem recebida por WebSocket durante o GET não é perdida', () => {
  const restSnapshot = [{ id: 10, createdAt: '2026-01-01T00:00:10Z' }];
  let messages = [{ id: 10, createdAt: '2026-01-01T00:00:10Z' }];

  // WebSocket chega enquanto o GET está em andamento.
  messages = mergeMessageLists(messages, [
    { id: 11, createdAt: '2026-01-01T00:00:11Z', content: 'ws' },
  ]);
  // A resposta REST traz um snapshot anterior à mensagem do WS.
  messages = mergeMessageLists(messages, restSnapshot);

  assert.deepEqual(Array.from(messages, (m) => m.id), [10, 11]);
  assert.equal(messages.find((m) => m.id === 11).content, 'ws');
});

test('31. mensagens de canal durante o GET são preservadas e scroll obsoleto é evitado', () => {
  const gate = createRequestGate();
  const key = 'channel:7';
  const staleRequest = gate.begin(key);

  let channelMessages = [{ id: 1, createdAt: '2026-01-01T00:00:01Z' }];
  // WS/Socket.IO durante o GET.
  channelMessages = mergeMessageLists(channelMessages, [
    { id: 2, createdAt: '2026-01-01T00:00:02Z' },
  ]);
  // REST resolve com snapshot antigo.
  channelMessages = mergeMessageLists(channelMessages, [
    { id: 1, createdAt: '2026-01-01T00:00:01Z' },
  ]);

  assert.deepEqual(Array.from(channelMessages, (m) => m.id), [1, 2]);

  const freshRequest = gate.begin(key);
  const scrolls = [];
  if (gate.isCurrent(key, staleRequest)) scrolls.push('stale');
  if (gate.isCurrent(key, freshRequest)) scrolls.push('fresh');
  assert.deepEqual(scrolls, ['fresh']);
});

test('32. merge de histórico mantém deduplicação e idempotência', () => {
  const once = mergeMessageLists([{ id: 1, content: 'a' }], [{ id: 1, content: 'a' }]);
  const twice = mergeMessageLists(once, [{ id: 1, content: 'a' }]);
  assert.equal(twice, once);

  // Mesma mensagem por WS e por REST: consolida por id.
  const both = mergeMessageLists(
    [{ id: 1, content: 'ws' }],
    [{ id: 1, content: 'rest' }]
  );
  assert.equal(both.length, 1);
  assert.equal(both[0].content, 'rest');

  // Pendente + confirmação: consolida por clientRequestId.
  const confirmed = mergeMessageLists(
    [{ clientRequestId: 'req-1', content: 'oi', status: 'pending' }],
    [{ id: 9, clientRequestId: 'req-1', content: 'oi' }]
  );
  assert.equal(confirmed.length, 1);
  assert.equal(confirmed[0].id, 9);
});

test('33. mensagens pendentes são preservadas no merge de histórico', () => {
  const pending = {
    clientRequestId: 'req-2',
    content: 'pendente',
    status: 'pending',
  };
  const merged = mergeMessageLists([pending], [{ id: 5, content: 'histórico' }]);

  assert.equal(merged.length, 2);
  const kept = merged.find((m) => m.clientRequestId === 'req-2');
  assert.equal(kept.status, 'pending');
  assert.equal(kept.id, undefined);

  // ACK posterior reconcilia sem duplicar.
  const acked = mergeMessageLists(merged, [
    { id: 6, clientRequestId: 'req-2', content: 'pendente' },
  ]);
  assert.equal(acked.filter((m) => m.clientRequestId === 'req-2').length, 1);
  assert.equal(acked.find((m) => m.clientRequestId === 'req-2').id, 6);
});

test('34. gate isola recursos diferentes', () => {
  const gate = createRequestGate();
  const dm = gate.begin('dm:1');
  const channel = gate.begin('channel:7');
  const otherChannel = gate.begin('channel:8');

  assert.equal(gate.isCurrent('dm:1', dm), true);
  assert.equal(gate.isCurrent('channel:7', channel), true);
  assert.equal(gate.isCurrent('channel:8', otherChannel), true);

  const channelNext = gate.begin('channel:7');
  assert.equal(gate.isCurrent('channel:7', channel), false);
  assert.equal(gate.isCurrent('channel:7', channelNext), true);
  // Não invalida outros recursos.
  assert.equal(gate.isCurrent('dm:1', dm), true);
  assert.equal(gate.isCurrent('channel:8', otherChannel), true);
});
