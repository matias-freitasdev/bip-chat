# Testes E2E do Bip Chat (Playwright)

Suíte de testes ponta a ponta do fluxo de autenticação e comunicação em tempo
real do Bip Chat, executada em navegador real (Chromium).

Cobertura:

- E2E-01: login e emissão de ticket.
- E2E-02: WebSocket de conversa, envio e recebimento entre dois usuários.
- E2E-03: notificação privada entregue apenas ao destinatário.
- E2E-04: reconexão automática com novo ticket.
- E2E-05: logout encerra as conexões e não reconecta.
- E2E-06: autenticação inválida (ticket inexistente/reutilizado, JWT na URL).
- E2E-07: JWT e ticket não aparecem em URLs nem no console.
- E2E-08: tela inicial com escolha entre e-mail e Google.
- E2E-09: retorno OAuth com erro seguro e limpeza da URL.

## Pré-requisitos

- Linux (testado em Ubuntu), Python 3.12 com o `.venv` do projeto já criado.
- Node.js 18+ (testado com Node 24) e npm.
- Portas livres: 8080 (frontend) e 8100 (backend de teste).

## Instalação (a partir da raiz do repositório)

```bash
cd e2e
npm ci                      # ou: npm install
npx playwright install chromium
```

O backend de teste usa o próprio `.venv` do projeto, com SQLite isolado em
`e2e/.tmp/` (criado automaticamente). Nenhum dado de produção é usado.

## Execução

```bash
cd e2e

npx playwright test                       # suíte completa (Chromium)
npx playwright test tests/auth.spec.js     # um arquivo
npx playwright test -g "E2E-02"            # um cenário pelo nome
npx playwright test --headed              # com navegador visível
```

O `playwright.config.js` sobe automaticamente:

- Backend: `uvicorn app.main:socket_app` em `http://127.0.0.1:8100`, com
  `DATABASE_URL` apontando para um SQLite novo em `e2e/.tmp/`.
- Frontend: `python serve_frontend.py` em `http://127.0.0.1:8080`
  (reaproveitado se já estiver rodando).

Os testes abrem o app com `?api=http://127.0.0.1:8100`, que aponta o frontend
para o backend de teste (sem alterar configuração de produção).

## Relatórios e evidências

- Relatório HTML: `e2e/playwright-report/` → `npx playwright show-report`
- Trace de falha: `npx playwright show-trace test-results/<pasta>/trace.zip`
- Screenshot de falha em `e2e/test-results/`

## Problemas comuns

- **Porta em uso**: encerre o processo na 8100/8080 ou ajuste o config.
- **Chromium não encontrado**: rode `npx playwright install chromium`.
- **Bibliotecas de sistema ausentes**: `sudo npx playwright install-deps chromium`
  (requer sudo).
- **Banco “readonly”**: use um banco novo por execução (a config já gera nomes
  únicos; não apague o SQLite enquanto o backend roda).
- **Testes de subprotocolo falhando**: o servidor precisa selecionar um dos
  subprotocolos oferecidos (`bip-v1`), exigência do navegador.
