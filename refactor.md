# Refactor: Migração de WebSocket nativo para Socket.IO

## Contexto do projeto

Estamos trabalhando no Bip Chat, uma aplicação de chat com:

- **Backend:** Python + FastAPI.
- **Frontend:** HTML, CSS e JavaScript vanilla.
- **Autenticação:** JWT.
- **Banco de dados:** SQLModel / SQLAlchemy AsyncSession.
- **Comunicação em tempo real:** WebSocket nativo.
- **Hospedagem:** Render.
- **Infraestrutura de comunicação:** ConnectionManager, NotificationConnectionManager e PresenceManager.
- **Sincronização e estado do frontend:** Store próprio com persistência e renderização da aplicação.

Atualmente, o frontend mantém conexões WebSocket independentes para notificações e conversas. Isso gera complexidade de gerenciamento, reconexão, presença e sincronização.

Queremos migrar para **Socket.IO**, utilizando `python-socketio` no backend e `socket.io-client` no frontend.

## Objetivo principal

Refatorar a comunicação em tempo real para utilizar uma única conexão Socket.IO por aba do navegador, substituindo as conexões WebSocket nativas independentes.

A comunicação deverá ser organizada através de eventos e rooms.

A migração precisa preservar todas as funcionalidades existentes, incluindo:

- Mensagens em tempo real.
- Notificações.
- Contador de notificações não lidas.
- Presença online/offline.
- Indicadores de digitação.
- Atualizações de mensagens.
- Atualizações de conversas e grupos.
- Entrada e saída de conversas.
- Remoção de usuários de conversas.
- Sincronização após reconexão.

Não implemente funcionalidades novas sem necessidade. Priorize preservar o comportamento atual.

---

## 1. Antes de implementar: análise do projeto

Faça uma análise completa do repositório antes de alterar qualquer arquivo.

Identifique:

1. Todos os endpoints WebSocket existentes.
2. Todos os eventos recebidos e enviados pelo frontend.
3. Todos os eventos recebidos e enviados pelo backend.
4. Todos os locais que utilizam `manager`, `notification_manager` e `presence_manager`.
5. Todos os pontos que dependem de `connection_id`, `conversation_id` ou `user_id`.
6. Todas as regras de autorização de acesso às conversas.
7. Como o JWT é validado atualmente.
8. Como o frontend realiza reconexão e polling de fallback.
9. Como as mensagens são persistidas e transmitidas.
10. Como o Render inicializa a aplicação ASGI.

Não presuma nomes de arquivos, funções ou estruturas. Inspecione o código real.

Antes de implementar, apresente um resumo da arquitetura atual e um plano de migração.

## 2. Backend: instalação e configuração do Socket.IO

Utilize:

```bash
pip install "python-socketio[asgi]"
```

Configure o Socket.IO utilizando o modo ASGI.

A aplicação FastAPI deve continuar funcionando normalmente para todas as rotas HTTP.

Exemplo conceitual:

```python
import socketio

sio = socketio.AsyncServer(
    async_mode="asgi",
    cors_allowed_origins=[
        "https://SEU_FRONTEND"
    ],
)

socket_app = socketio.ASGIApp(
    sio,
    other_asgi_app=fastapi_app,
)
```

Adapte a inicialização real do projeto.

Requisitos:

- Preservar todos os endpoints REST.
- Preservar middlewares.
- Preservar dependências do FastAPI.
- Preservar tratamento global de exceções.
- Configurar corretamente CORS.
- Não criar uma segunda aplicação FastAPI desnecessariamente.
- Garantir que o Render inicialize a aplicação ASGI correta.
- Não expor o servidor Socket.IO sem autenticação nos eventos privados.

## 3. Autenticação e autorização

Utilize o mecanismo de autenticação existente.

A função `validate_token_password_version()` já realiza:

- Decodificação do JWT.
- Validação da assinatura.
- Verificação de expiração.
- Consulta do usuário.
- Validação de `password_version`.
- Verificação de que o token é do tipo `access`.

Reaproveite essa lógica.

O cliente deverá enviar o token no handshake:

```javascript
const socket = io(API_URL, {
    auth: {
        token: accessToken
    },
    reconnection: true
});
```

No backend:

```python
@sio.event
async def connect(sid, environ, auth):
    ...
```

Cuidados obrigatórios:

- Validar o token antes de aceitar a conexão.
- Rejeitar tokens inválidos ou expirados.
- Não confiar em `user_id` enviado pelo frontend.
- Associar o `sid` autenticado ao usuário correspondente.
- Revalidar permissões nas operações sensíveis.
- Validar a participação do usuário antes de permitir entrada em uma conversa.
- Impedir acesso a conversas de outros usuários.
- Não registrar JWTs completos nos logs.
- Implementar tratamento adequado para revogação de sessão.

A autenticação deve ser centralizada, evitando duplicação de código entre eventos.

A conexão Socket.IO deverá possuir um contexto autenticado associado ao `sid`.

## 4. Arquitetura de rooms

Utilize rooms para organizar a comunicação.

Padrão:

```text
user:{user_id}
conversation:{conversation_id}
```

Cada conexão autenticada deve entrar automaticamente na room:

```text
user:{user_id}
```

A entrada em uma conversa deve ser feita através de evento explícito:

```javascript
socket.emit("conversation:join", {
    conversation_id: 123
});
```

O backend deve:

1. Identificar o usuário através do `sid`.
2. Consultar e validar a participação na conversa.
3. Rejeitar a operação caso não tenha autorização.
4. Adicionar o `sid` à room correspondente.

Saída:

```javascript
socket.emit("conversation:leave", {
    conversation_id: 123
});
```

A saída também deve validar o contexto e limpar os registros necessários.

Não permita que o cliente entre diretamente em rooms sem autorização.

## 5. Padronização dos eventos

Analise os eventos já existentes e crie um mapeamento entre os eventos antigos e os novos.

Utilize nomes organizados por domínio.

Sugestão inicial:

### Mensagens

```text
message:send
message:new
message:updated
message:deleted
message:read
```

### Conversas

```text
conversation:join
conversation:leave
conversation:updated
conversation:created
conversation:deleted
```

### Notificações

```text
notification:new
notification:read
notification:unread_count
notification:mark_as_read
notification:mark_all_as_read
```

### Presença

```text
presence:update
presence:snapshot
```

### Digitação

```text
typing:start
typing:stop
```

### Conexão

```text
connection:ready
connection:error
```

Esses nomes são sugestões. Preserve os contratos existentes quando houver dependências importantes.

Documente o payload de cada evento.

Sempre que possível, utilize acknowledgements do Socket.IO para operações que precisam retornar sucesso ou erro ao cliente.

Exemplo:

```javascript
socket.emit("message:send", payload, (response) => {
    if (!response?.success) {
        console.error(response?.error);
    }
});
```

No backend, implemente os handlers retornando respostas estruturadas.

Não confunda o acknowledgement com a confirmação de persistência: operações de escrita só devem retornar sucesso depois que a transação necessária tiver sido concluída.

## 6. Refatoração dos managers

Atualmente existem:

- `ConnectionManager`
- `NotificationConnectionManager`
- `PresenceManager`

Avalie a necessidade de cada um após a introdução das rooms.

O Socket.IO deverá ser responsável pelo gerenciamento das conexões e pela distribuição de eventos.

Evite manter duas estruturas independentes de conexões que representem a mesma informação.

O `PresenceManager` poderá continuar existindo, mas deverá trabalhar com os identificadores e o ciclo de vida das conexões Socket.IO.

Requisitos:

- Registrar conexão no evento `connect`.
- Remover conexão no evento `disconnect`.
- Suportar múltiplas abas e dispositivos por usuário.
- Não marcar um usuário como offline quando apenas uma de suas conexões for encerrada.
- Atualizar presença somente quando houver transição real entre online e offline.
- Limpar corretamente as estruturas internas.
- Não manter referências a sessões desconectadas.
- Garantir que a remoção de um usuário de uma conversa invalide suas sessões de acesso àquela conversa.

Avalie a substituição do mecanismo atual de `session_tokens` por uma estratégia compatível com Socket.IO.

Não remova a proteção contra revogação de acesso após remoção de um participante.

## 7. Presença e heartbeat

Socket.IO já possui mecanismos próprios de heartbeat no nível do transporte.

Evite implementar um segundo heartbeat de aplicação sem necessidade.

Entretanto, a presença de negócio precisa continuar funcionando corretamente.

Diferencie:

- Conexão de transporte ativa.
- Usuário autenticado.
- Usuário conectado em uma ou mais abas.
- Usuário participante de uma conversa.

O usuário só deve ser considerado offline quando não possuir nenhuma conexão ativa relevante.

Remova a dependência de um heartbeat manual que possa expirar conexões válidas.

Se houver necessidade de timeout de presença, implemente-o considerando o ciclo de vida real das conexões.

## 8. Redis e escalabilidade

Prepare a arquitetura para múltiplos processos e instâncias.

Utilize `AsyncRedisManager` do `python-socketio` caso o projeto já possua Redis configurado.

Exemplo conceitual:

```python
mgr = socketio.AsyncRedisManager(REDIS_URL)

sio = socketio.AsyncServer(
    async_mode="asgi",
    client_manager=mgr,
)
```

Requisitos:

- Compartilhar eventos entre processos.
- Permitir que uma instância envie eventos para usuários conectados em outra.
- Não depender de dicionários Python locais para distribuição global de mensagens.
- Considerar presença distribuída.
- Evitar inconsistência de presença entre instâncias.
- Não assumir que o Redis adapter, sozinho, resolve todo o estado de negócio.

Verifique as limitações do ambiente de hospedagem.

Se houver múltiplas instâncias com long-polling habilitado, avalie a necessidade de sticky sessions no balanceador.

Não force WebSocket-only sem avaliar as consequências para fallback e infraestrutura.

## 9. Frontend: refatoração do cliente

Remova a implementação de conexões WebSocket nativas.

Atualmente existe uma estrutura semelhante a:

```javascript
this.conversationSockets = new Map();
this.notificationSocket = null;
```

Substitua por uma conexão Socket.IO centralizada.

Estrutura conceitual:

```javascript
class SocketClient {
    constructor() {
        this.socket = null;
    }

    connect(token) {
        // Criar conexão Socket.IO
    }

    disconnect() {
        // Encerrar conexão
    }

    joinConversation(conversationId) {
        // Entrar na room
    }

    leaveConversation(conversationId) {
        // Sair da room
    }

    emit(event, payload, callback) {
        // Emitir evento
    }

    on(event, callback) {
        // Registrar listener
    }

    off(event, callback) {
        // Remover listener
    }
}
```

A implementação final deve seguir os padrões existentes no projeto.

Requisitos:

- Uma única conexão por aba.
- Reconexão automática.
- Backoff configurável.
- Recuperação após troca de rede.
- Atualização de autenticação após refresh do JWT.
- Desconexão no logout.
- Limpeza dos listeners ao destruir componentes ou encerrar sessões.
- Evitar listeners duplicados após reconexões.
- Não recriar a conexão a cada renderização.
- Não disparar `loadDashboardData()` a cada reconexão indiscriminadamente.

Ao reconectar, o frontend deverá recuperar as rooms necessárias com base no estado atual da aplicação.

A conexão deve ser gerenciada fora de `renderApp()`.

## 10. Sincronização e Store

O frontend possui uma Store própria e uma função `renderApp()` que reconstrói a interface.

Preserve a arquitetura atual, mas evite que eventos Socket.IO provoquem sincronizações completas desnecessárias.

Requisitos:

- Atualizar somente os dados afetados pelo evento.
- Evitar requisições REST redundantes.
- Deduplicar sincronizações concorrentes.
- Não disparar `loadDashboardData()` para cada evento recebido.
- Utilizar REST para recuperação de dados quando necessário.
- Utilizar Socket.IO para atualizações em tempo real.
- Evitar `setState()` quando o estado não mudou.
- Evitar listeners duplicados.

A sincronização inicial do dashboard deve continuar existindo.

Em caso de reconexão, implemente uma estratégia de recuperação consistente, sem presumir que todos os eventos perdidos serão recuperados automaticamente.

## 11. Tratamento de falhas

Implemente tratamento para:

- Token inválido.
- Token expirado.
- Usuário removido de uma conversa.
- Falha de conexão.
- Reconexão.
- Desconexão voluntária.
- Perda de conectividade.
- Erros de autorização.
- Falha ao persistir mensagens.
- Falha ao enviar eventos.
- Reinicialização do servidor.

Não utilize blocos `except Exception: pass` para esconder falhas relevantes.

Registre logs estruturados, sem informações sensíveis.

Diferencie erros de transporte, autenticação, autorização e persistência.

## 12. Migração gradual

Faça a migração em etapas:

### Etapa 1: Infraestrutura

- Instalar e configurar `python-socketio`.
- Integrar Socket.IO ao ASGI.
- Preservar as rotas HTTP.
- Configurar CORS.
- Validar o handshake.

### Etapa 2: Notificações

- Migrar notificações.
- Migrar contador de não lidas.
- Migrar marcação de notificações como lidas.
- Validar reconexão.
- Validar presença.

### Etapa 3: Conversas

- Migrar entrada e saída de rooms.
- Migrar envio e recebimento de mensagens.
- Migrar atualizações e exclusões.
- Migrar indicadores de digitação.
- Preservar autorização de participantes.

### Etapa 4: Presença

- Migrar gerenciamento de conexões.
- Suportar múltiplas abas.
- Garantir transições online/offline.
- Remover dependências dos managers antigos que não forem mais necessários.

### Etapa 5: Redis e escalabilidade

- Configurar Redis manager.
- Validar comunicação entre processos.
- Avaliar presença distribuída.
- Validar comportamento com múltiplas instâncias.

### Etapa 6: Limpeza

- Remover endpoints WebSocket antigos quando não houver mais consumidores.
- Remover código obsoleto.
- Remover polling de fallback que deixou de ser necessário.
- Atualizar documentação e dependências.

Não remova os endpoints antigos antes de validar completamente a migração.

---

## 13. Testes obrigatórios

Crie ou atualize testes para cobrir:

### Autenticação

- Conexão com JWT válido.
- Conexão com JWT expirado.
- Conexão com token inválido.
- Conexão com refresh token.
- Revogação por alteração de senha.

### Conversas

- Usuário autorizado entra na room.
- Usuário não autorizado é rejeitado.
- Mensagem enviada chega aos participantes.
- Usuário removido perde acesso imediatamente.
- Usuário desconectado deixa de receber mensagens.

### Notificações

- Usuário recebe notificações.
- Contador de não lidas é sincronizado.
- Marcação de leitura funciona.
- Múltiplas abas recebem atualizações corretamente.

### Presença

- Primeiro dispositivo conecta: online.
- Segundo dispositivo conecta: permanece online.
- Primeiro dispositivo desconecta: permanece online.
- Último dispositivo desconecta: offline.

### Reconexão

- Reconexão após perda de rede.
- Recuperação das rooms.
- Ausência de listeners duplicados.
- Ausência de sincronizações REST redundantes.

### Escalabilidade

Se Redis estiver configurado:

- Conexões em processos diferentes.
- Emissão de eventos entre processos.
- Atualização consistente de presença.

---

## 14. Critérios de aceitação

A refatoração só estará concluída quando:

1. O frontend utilizar uma única conexão Socket.IO por aba.
2. Notificações funcionarem em tempo real.
3. Mensagens funcionarem em tempo real.
4. Rooms respeitarem as permissões dos usuários.
5. Reconexão automática funcionar.
6. Presença suportar múltiplas abas.
7. A sincronização REST não entrar em loop.
8. Não existirem listeners duplicados.
9. O backend continuar servindo todas as rotas HTTP.
10. Os testes de autenticação, autorização e comunicação passarem.
11. A aplicação funcionar corretamente no ambiente de hospedagem.

## 15. Diretrizes de implementação

- Não reescreva o projeto inteiro.
- Não altere funcionalidades que não estejam relacionadas à comunicação em tempo real.
- Reaproveite serviços, repositories e regras de negócio existentes.
- Preserve os contratos REST.
- Não duplique lógica de autenticação.
- Não confie em IDs enviados pelo frontend para autorização.
- Não utilize estado global em memória como solução de escalabilidade.
- Não introduza abstrações desnecessárias.
- Mantenha tipagem e organização consistentes com o código existente.
- Respeite a arquitetura atual do projeto.
- Consulte a documentação oficial do `python-socketio` para decisões de implementação.
- Não invente APIs ou parâmetros da biblioteca.

## 16. Entrega final

Ao concluir, apresente:

1. Resumo das alterações realizadas.
2. Arquivos criados, modificados e removidos.
3. Mapeamento dos eventos antigos para os novos.
4. Arquitetura final de comunicação.
5. Configurações necessárias no Render.
6. Variáveis de ambiente necessárias.
7. Alterações necessárias no frontend.
8. Dependências adicionadas ou removidas.
9. Testes executados e respectivos resultados.
10. Pendências ou limitações identificadas.

**Importante:** não considere a tarefa concluída apenas porque a conexão Socket.IO foi estabelecida. O objetivo é migrar corretamente todo o fluxo de comunicação em tempo real, preservando segurança, consistência, presença e comportamento da aplicação.
## Etapa 1 — Análise completa (2026-12-05)

### 1. Endpoints WebSocket existentes
- `/ws/conversations/{conversation_id}` (app/routers/websocket.py:21)
- `/ws/notifications` (app/routers/websocket.py:273)

### 2. Eventos frontend/backend
- Conversas: client→server: `message`, `typing:start`, `typing:stop`. Server→client: `message`, `typing:start`, `typing:stop`, `error`, `group.*`, `message.deleted`.
- Notificações: client→server: `mark_as_read`, `mark_all_as_read`. Server→client: `unread_count`, `presence:snapshot`, `presence:update`, `friend_request_*`, `group_member_*`, `error`, `session_expired`.

### 3. Locais que usam managers
- `manager` (ConnectionManager): websocket.py.
- `notification_manager` (NotificationConnectionManager): websocket.py.
- `presence_manager` (PresenceManager): websocket.py, main.py.

### 4. Dependências de IDs
- `connection_id` (UUID): PresenceManager.
- `conversation_id` (int): ConnectionManager.
- `user_id` (int): NotificationConnectionManager; resolvido do JWT sub.

### 5. Autorização de conversas
- JWT válido; conversa existe; se group_id, exige Channel; usuário participante; session token invalidado em kick.

### 6. Validação JWT
- `validate_token_password_version` (security.py:94-125).

### 7. Reconexão/polling frontend
- Exponencial custom (1s→30s); safety polling 5s; syncNow no onopen; processedIds Set.

### 8. Persistência/transmissão de mensagens
- `ConversationService.send_message` persiste; broadcast via ConnectionManager; echo ao remetente.

### 9. Inicialização ASGI no Render
- Dockerfile: `uvicorn app.main:socket_app`; lifespan: create_db, presença callback, cleanup loop 15s.

### 10. Conflitos WS nativo / Socket.IO / polling
- 3 mecanismos coexistindo; polling nunca para em instabilidade; multi-socket churn; renderApp rebuild a cada setState.

### Dependências e riscos
- Testes dependem de `app` ser FastAPI (dependency_overrides) → mantido `app` como FastAPI, `socket_app` para Render.
- Frontend Socket.IO é complementar (helpers + listeners), WS nativo ainda principal.

### Plano de implementação (etapas pequenas)
1. Validar Socket.IO em staging (cobertura total).
2. Migrar frontend para Socket.IO (incremental).
3. Remover polling (após validação).
4. Remover WS nativo.
5. Render incremental.
6. Limpeza de legado.

Aguardando aprovação antes de implementação.

## Etapa 3 — Validação estática de autenticação Socket.IO (2026-12-05)

### Evidências
- Handler `connect` em `app/socketio_server.py`:
  - Recebe `auth` (dict) e extrai `auth.get("token")`.
  - Se ausente → `raise ConnectionRefusedError("missing token")`.
  - Chama `validate_token_password_version(token, session)` antes de aceitar.
  - Se `None` → `raise ConnectionRefusedError("invalid token")`.
  - Associa `sid` ao usuário via `sio.save_session(sid, {"user_id": user.id, ...})` e `enter_room(sid, f"user:{user.id}")`.
- `disconnect` chama `presence_manager.unregister(conn_id)` (limpeza).
- Nenhum evento é registrado antes de `connect` (handlers são eventos separados).
- Tokens não são logados.

### Cenários sem teste de integração real
- Conexão com JWT válido/expirado/inválido/tipo incorreto/password_version incompatível/usuário inexistente/sem token.
- Limpeza do contexto após desconexão.
- Associação sid→usuário.

### Status
- Etapa 3: implementação concluída, validação de integração pendente.
- Testes executados: `test_socketio_auth.py` (1 passed), `test_auth.py` (existente).
- Limitações: handshake real não testado (requer servidor ASGI em teste).
- Validação obrigatória antes de produção: handshake com token válido/inválido/expirado; revogação por password_version; limpeza no disconnect.

## Etapa 3 — Ciclo de vida da conexão (2026-12-05)

### Evidências
- `connect`: `conn_id = str(uuid.uuid4())`; `presence_manager.register(ConnectionInfo(..., connection_id=conn_id, ...))`; `sio.save_session(sid, {"user_id": user.id, "conn_id": conn_id})`.
- `disconnect`: `sess = await sio.get_session(sid)`; `conn_id = sess.get("conn_id")`; `await presence_manager.unregister(conn_id)`.
- Múltiplas abas: PresenceManager mantém `_connections[user_id][conn_id]`; desregistro remove apenas a conexão correspondente; usuário permanece online enquanto houver outras conexões.

### Conclusão
- Ciclo de vida consistente. Nenhuma correção necessária.

### Validação
- Testes executados: `test_socketio_auth.py` (1 passed), `test_auth.py` (existente).
- Limitações: handshake real não testado.

## Etapa 4 — Verificação complementar (2026-12-05)

### Evidências
- `ConversationParticipant` (app/models/conversation_participant.py) é o vínculo direto usuário↔conversa (privada ou canal de grupo), com UniqueConstraint.
- `conversation_join` valida existência da conversa e participação via `ConversationParticipant` (app/socketio_server.py). Para canais de grupo, a participação no canal é o vínculo válido.
- Usuário removido do grupo perde o registro de participante do canal → `conversation_join` rejeita com "not a participant".
- `conversation_leave` usa `sid` da sessão autenticada (não aceita user_id do cliente).
- Testes atuais verificam apenas registro dos handlers, não regras de autorização real (limitação documentada).

### Conclusão
- Regras de autorização coerentes com o modelo existente. Nenhuma correção necessária.
- Testes de autorização real pendentes para staging (handshake + DB).

## Etapa 5 — Padronização de eventos e payloads Socket.IO (2026-12-05)

### Eventos (cliente → servidor)

| Evento | Payload | Ack sucesso | Ack erro |
|---|---|---|---|
| `conversation:join` | `{ conversation_id: int }` | `{ success: true }` | `{ success: false, error: { code, message } }` |
| `conversation:leave` | `{ conversation_id: int }` | `{ success: true }` | `{ success: false, error }` |
| `message:send` | `{ conversation_id: int, content: string }` | `{ success: true, message: {...} }` | `{ success: false, error }` |
| `typing:start` | `{ conversation_id: int }` | `{ success: true }` | — |
| `typing:stop` | `{ conversation_id: int }` | `{ success: true }` | — |
| `notification:mark_as_read` | `{ notification_id: int }` | `{ success: true }` | `{ success: false, error }` |
| `notification:mark_all_as_read` | `{}` | `{ success: true }` | `{ success: false, error }` |

### Eventos (servidor → cliente)

| Evento | Payload |
|---|---|
| `notification:unread_count` | `{ count: int }` |
| `notification:new` | `{ id, ... }` |
| `presence:snapshot` | `{ online_users: int[] }` |
| `presence:update` | `{ user_id: int, status: "online"\|"offline" }` |
| `message:new` | `{ id, conversation_id, sender_id, sender_name, sender_avatar_url, sender_frame_id, content, created_at, reply_to_* }` |
| `typing:start` | `{ user_id, conversation_id }` |
| `typing:stop` | `{ user_id, conversation_id }` |

### Padrão de ack
- Sucesso: `{ "success": true, "data": {} }` (alguns retornam `message`).
- Erro: `{ "success": false, "error": { "code": "...", "message": "..." } }`.

### Limitações
- Eventos ainda não padronizados com códigos de erro estruturados em todos os handlers.
- Frontend WS nativo usa formato `{ type, data }` diferente; compatibilidade preservada.
- Payloads não validados por schema Pydantic no Socket.IO (validação manual).

### Testes
- Existentes: `test_socketio_auth.py` (3 passed), `test_websocket.py` (passou).
- Novos testes de payload/ack não adicionados (requer harness ASGI).

## Etapa 5 — Auditoria final (2026-12-05)

### Handlers alterados
- notification_mark_as_read, notification_mark_all_as_read, conversation_join, conversation_leave, message_send, typing_start, typing_stop.

### Formato de ack
- Todos os handlers de ação retornam `{success, data}` ou `{success, error: {code, message}}`.

### Inconsistências corrigidas
- `str(e)` substituído por `{code: "INTERNAL_ERROR", message: str(e)}`.

### Testes executados
- tests/test_socketio_auth.py (3 passed)
- tests/test_socketio_integration.py (3 passed)
- Total: 6 passed.

### Pendências
- Payloads validados manualmente (sem schema).
- Testes de payload inválido/DB falha dependem de harness ASGI.
- Frontend nativo preserva formato `{type, data}` (compatibilidade).

## Etapa 6 — Migração gradual frontend (2026-12-05)

### Estado
- Conexão Socket.IO única por aba iniciada em window.onload (se sessão) e connectSocketIO(token).
- Helpers: joinSocketIOConversation, leaveSocketIOConversation, sendSocketIOMessage, sendSocketIOTyping, markSocketIONotificationRead, markSocketIOAllNotificationsRead.
- Listeners: message:new, typing:start/stop, presence:update, notification:new, notification:unread_count.
- WS nativo e polling mantidos como fallback.
- Deduplicação de mensagens via processedIds (existente).

### Funcionalidades migradas (parcial)
- Notificações: listener unread_count/new (parcial).
- Mensagens: listener message:new delegando para handleIncomingMessage (parcial).
- Presença: listener presence:update (parcial).
- Digitação: listener typing:start/stop (parcial).

### Funcionalidades ainda em WS nativo/polling
- Envio de mensagens (sendDmMessage/sendChannelMessage usam REST/WS nativo).
- Reconexão e safety polling.
- Sincronização completa (loadDashboardData).

### Riscos
- Duplicação de mensagens se ambos WS nativo e Socket.IO ativos.
- Foco/cursor não protegidos contra rebuild (renderApp).

### Testes
- test_socketio_auth.py (3 passed), test_socketio_integration.py (3 passed), test_websocket.py (passou).
- Regressão de foco não automatizada.

### Próximos passos
- Substituir envio por sendSocketIOMessage gradualmente.
- Desativar polling após validação.
- Remover WS nativo após estabilidade comprovada.

## Etapa 6.1 — Investigação de migração de envio (2026-12-05)

### Fluxo atual (sendDmMessage)
- veja.html:2815-2844: valida input, convId, chama REST POST /conversations/{id}/messages com {content, reply_to_id}.
- Resposta `created` usada para construir `msg` (id, senderId, senderName, senderAvatar, senderFrameId, content, timestamp, replyTo*).
- Atualiza store, scroll, limpa input, stopTyping.

### Diferenças de payload
- REST: body JSON `{content, reply_to_id}` → retorna Message completo.
- Socket.IO `message:send`: `{conversation_id, content}` → ack `{success, data: {message: {...}}}` com campos similares (id, conversation_id, sender_id, content, created_at, reply_to_*).

### Proposta de adaptação mínima
1. Extrair função `transportSendMessage(convId, text, replyToId)` que:
   - Se `window.__socketio` conectado: `sendSocketIOMessage(convId, text, cb)` e retornar `res.data.message`.
   - Senão: REST (atual).
2. Manter construção do `msg` a partir do objeto retornado (normalizar campos).
3. Deduplicação: usar `processedIds` para ignorar echo duplicado.
4. Limpar input apenas após confirmação (success).
5. Fallback controlado: se Socket.IO falhar (timeout/erro), tentar REST uma vez; marcar flag para evitar duplo envio.

### Riscos
- Normalização de campos (created_at vs timestamp).
- Duplicação se ambos transportes ativos (mitigar com flag `sending`).
- Retry pode duplicar se ack perdido (mitigar com idempotency key).

### Testes necessários
- Envio via Socket.IO mock (ack success).
- Fallback REST quando Socket.IO indisponível.
- Dedup por processedIds.
- Falha de DB → input preservado.

### Status
- Investigação concluída. Nenhuma alteração de código. Aguardando aprovação.

## Etapa 6.1 — Correção de segurança do fallback (2026-12-05)

### Implementação
- `transportSendMessage` agora diferencia:
  - Socket.IO indisponível antes de emitir → retorna null (permite REST).
  - Erro explícito (ack success=false) → retorna `{__error}` (sem fallback).
  - Timeout após emissão → retorna `{__timeout}` (sem fallback, input preservado).
  - Sucesso → retorna mensagem persistida.
- `sendDmMessage` trata `__timeout`/`__error` retornando sem limpar input.

### Testes executados
- test_socketio_auth.py (3 passed)
- test_socketio_integration.py (3 passed)

### Limitações
- Idempotência no backend não implementada.
- Envio em grupos ainda via REST/WS nativo.
- Deduplicação por chave não implementada.

## Etapa 6.1 — Auditoria final (2026-12-05)

### Evidências
- `transportSendMessage`: timeout → `{__timeout}` sem REST; erro explícito → `{__error}` sem fallback; indisponível → null (REST permitido); sucesso → mensagem.
- `sendDmMessage`: trata `__timeout`/`__error` com return (input preservado); sucesso constrói `msg` e limpa input após.
- Deduplicação: backend usa `skip_sid` no broadcast, evitando echo ao remetente; `processedIds` cobre duplicatas.

### Testes
- Automatizados: test_socketio_auth.py (3), test_socketio_integration.py (3) = 6 passed.
- Verificados por inspeção: input/reply/store/scroll; timeout/fallback; dedup.

### Limitações
- Sem testes frontend (infraestrutura inexistente).
- Idempotência backend não implementada.
- Envio em grupos ainda via REST/WS nativo.

### Classificação
- Etapa 6.1: parcial (DMs migrados no transporte; grupos pendentes; idempotência pendente).

## Etapa 6.2 — Migração envio de grupos (2026-12-05)

### Implementação
- `sendChannelMessage` agora tenta `transportSendMessage` (Socket.IO) e fallback REST controlado.
- Backend `message:send` já suporta grupos via `ConversationParticipant`.

### Testes
- test_socketio_auth.py (3), test_socketio_integration.py (3) = 6 passed.

### Limitações
- Idempotência backend não implementada.
- WS nativo e polling mantidos.
- Sem testes frontend.

### Classificação
- DMs e grupos: transporte migrado parcialmente (Socket.IO preferencial, REST fallback).

## Auditoria final — notificações e mensagens (2026-12-05)

### Notificações
- Backend: accept_request marca notificação friend_request como lida para destinatário e envia unread_count.
- Frontend: acceptFriendRequest/rejectFriendRequest agora chamam loadDashboardData para atualizar lista/contador sem F5.

### Mensagens
- Eventos Socket.IO renomeados para nomes com ':' via @sio.on(...).
- sendDmMessage/sendChannelMessage usam transportSendMessage (Socket.IO preferencial, REST fallback controlado).
- Deduplicação via skip_sid + processedIds.

### Testes
- Automatizados: test_socketio_auth (3), test_socketio_integration (3) = 6 passed.
- Verificados por inspeção: sendDmMessage, sendChannelMessage, transportSendMessage, acceptFriendRequest.
- Testes manuais com duas contas não executados neste ambiente.

### Limitações
- Notificação de solicitação pode ainda aparecer até loadDashboardData completar (dedup de promise mitiga).
- Sem testes frontend automatizados.


#baixo explicacao do bug de duplicacao
# Investigação definitiva — duplicação

## Evidência no banco
- Mesagens duplicadas possuem `client_request_id = NULL`.
- Registros criados em pares com ~100ms de diferença.
- Isso indica que a idempotência não está sendo aplicada porque a chave não chega ao backend ou o envio ocorre duas vezes.

## Hipóteses
1. Frontend pode estar usando versão em cache.
2. Fallback REST pode estar executando mesmo após Socket.IO.
3. Listener/form submit pode disparar duas vezes.

## Status
Sem correção adicional. Aguardando validação manual e logs de rede.
