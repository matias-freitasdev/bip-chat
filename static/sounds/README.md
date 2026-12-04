# Efeitos sonoros da interface — Bip Chat

Esta pasta armazena os arquivos de áudio (efeitos sonoros) utilizados pela interface do Bip Chat.

Os sons aqui adicionados serão reproduzidos em momentos de interação do usuário, tais como:

- **Envio de mensagem**: reproduzido quando o usuário envia uma mensagem em um canal ou conversa direta.
- **Recebimento de mensagem**: reproduzido quando uma nova mensagem chega via WebSocket enquanto a conversa está aberta.
- **Notificação**: reproduzido para notificações gerais do sistema (ex.: convite de grupo, menção, solicitação de amizade).
- **Clique em botões**: reproduzido em interações de botões da interface (ex.: criar canal, renomear, excluir, entrar/sair de grupo).
- **Entrada e saída de chamadas**: reservado para uso futuro, caso funcionalidades de chamada de áudio/vídeo sejam implementadas.

## Recomendações de formato

Utilize arquivos curtos e leves, preferencialmente nos formatos:

- `.mp3`
- `.wav`
- `.ogg`

## Convenção de nomeação sugerida

Nomeie os arquivos de forma descritiva, em minúsculas e com hífens, por exemplo:

- `message-sent.mp3`
- `message-received.mp3`
- `notification.mp3`
- `button-click.mp3`
- `call-incoming.mp3`
- `call-ended.mp3`

## Integração

Os arquivos devem ser referenciados pelo frontend através da rota estática do backend (quando configurada) ou diretamente pelo caminho relativo da aplicação.

Não adicione arquivos binários de áudio neste README. Adicione apenas os arquivos de som nas subpastas ou diretamente neste diretório quando forem necessários.
