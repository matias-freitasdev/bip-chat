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