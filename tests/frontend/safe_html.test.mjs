// Testes dos helpers de escape por contexto (BipSafeHtml).
// Executar com:
//   node --test tests/frontend/safe_html.test.mjs

import test from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { fileURLToPath } from 'node:url';
import { dirname, join } from 'node:path';
import vm from 'node:vm';

const here = dirname(fileURLToPath(import.meta.url));
const html = readFileSync(join(here, '..', '..', 'veja.html'), 'utf8');

const START = '// ==== BIP_SAFE_HTML_START ====';
const END = '// ==== BIP_SAFE_HTML_END ====';
const start = html.indexOf(START);
const end = html.indexOf(END);
assert.ok(start >= 0 && end > start, 'bloco BIP_SAFE_HTML não encontrado em veja.html');

const context = vm.createContext({ window: {} });
vm.runInContext(html.slice(start, end), context, { filename: 'veja.html#BipSafeHtml' });
const { escapeHtml, escapeAttr, safeColor, safeMediaUrl } = context.window.BipSafeHtml;

const PAYLOADS = [
  '<img src=x onerror=alert(1)>',
  '"><script>alert(1)</script>',
  "' onmouseover='alert(1)",
  '</div><svg onload=alert(1)>',
  '${alert(1)}',
  'javascript:alert(1)',
];

test('1. escapeHtml neutraliza tags em contexto de texto', () => {
  for (const payload of PAYLOADS) {
    const escaped = escapeHtml(payload);
    assert.equal(escaped.includes('<'), false, `payload não escapado: ${payload}`);
    assert.equal(escaped.includes('>'), false, `payload não escapado: ${payload}`);
  }
  assert.equal(escapeHtml('<img src=x onerror=alert(1)>'), '&lt;img src=x onerror=alert(1)&gt;');
});

test('2. escapeAttr neutraliza tags e aspas em atributos', () => {
  for (const payload of PAYLOADS) {
    const escaped = escapeAttr(payload);
    assert.equal(escaped.includes('<'), false);
    assert.equal(escaped.includes('>'), false);
    assert.equal(escaped.includes('"'), false);
    assert.equal(escaped.includes("'"), false);
  }
  assert.equal(escapeAttr(`"><img src=x onerror='x'>`), '&quot;&gt;&lt;img src=x onerror=&#39;x&#39;&gt;');
});

test('3. nomes legítimos são preservados (com acentos, emoji e &)', () => {
  assert.equal(escapeHtml('João & María 🎉'), 'João &amp; María 🎉');
  assert.equal(escapeHtml('mensagem normal com <3'), 'mensagem normal com &lt;3');
  assert.equal(escapeAttr('Ana "Bia" O\'Neil'), 'Ana &quot;Bia&quot; O&#39;Neil');
});

test('4. safeColor aceita somente hex de 6 dígitos', () => {
  assert.equal(safeColor('#3B7A57'), '#3B7A57');
  assert.equal(safeColor('#abc123'), '#abc123');
  assert.equal(safeColor('red; background:url(x)'), '#6E6960');
  assert.equal(safeColor('expression(alert(1))'), '#6E6960');
  assert.equal(safeColor(null), '#6E6960');
});

test('5. safeMediaUrl limita formatos e origens de mídia', () => {
  // Caminhos relativos do próprio site/API (uma única barra).
  assert.equal(safeMediaUrl('/uploads/avatar.png'), '/uploads/avatar.png');

  // Protocol-relative e variantes com barras invertidas são rejeitados.
  assert.equal(safeMediaUrl('//evil.example/image.png'), '');
  assert.equal(safeMediaUrl('///evil.example/image.png'), '');
  assert.equal(safeMediaUrl('/\\evil.example/image.png'), '');

  // Formatos locais necessários para as prévias.
  assert.equal(safeMediaUrl('blob:https://site/123'), 'blob:https://site/123');
  assert.equal(safeMediaUrl('data:image/png;base64,abc'), 'data:image/png;base64,abc');
  assert.equal(safeMediaUrl('data:image/jpeg;base64,abc'), 'data:image/jpeg;base64,abc');
  assert.equal(safeMediaUrl('data:video/mp4;base64,abc'), 'data:video/mp4;base64,abc');

  // SVG pode carregar script em outros contextos e não é necessário.
  assert.equal(safeMediaUrl('data:image/svg+xml,<svg onload=alert(1)>'), '');
  assert.equal(safeMediaUrl('javascript:alert(1)'), '');
  assert.equal(safeMediaUrl('data:text/html,<script>alert(1)</script>'), '');
  assert.equal(safeMediaUrl('https://host-externo.example/a.png'), '');
});

test('6. nenhum sink perigoso removido voltou ao arquivo', () => {
  assert.equal(html.includes("ToastManager.show('Reproduzindo ${m.content}'"), false);
  assert.equal(html.includes('Actions.setReplyingTo(${m.id}, ${m.senderId}'), false);
});

test('7. sinks conhecidos de conteúdo permanecem escapados', () => {
  // Tripwire de regressão: estas expressões já causaram XSS quando
  // interpoladas cruas em templates HTML.
  const forbidden = [
    '${preview}',
    '${groupData.group_name}',
    '${m.senderName}',
    '${m.content}',
    '${n.title}',
    '${n.body}',
  ];
  for (const pattern of forbidden) {
    assert.equal(html.includes(pattern), false, `sink sem escape: ${pattern}`);
  }
});
