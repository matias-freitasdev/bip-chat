# Pedido de amizade em tempo real

## Estado atual
- Backend emite `notification:new` tipo `friend_request_received` via Socket.IO para `user:{addressee_id}`.
- Frontend possui listener e `handleFriendRequestReceived` que atualiza `friendRequests.incoming` e exibe toast.

## Possível causa do "precisa F5"
- Cache do navegador ou Socket.IO não autenticado para o usuário destinatário.
- UI não atualiza lista automaticamente se a aba de amigos não estiver aberta.

## Recomendação
- Verificar se o destinatário está conectado ao Socket.IO (console).
- Abrir aba de amigos para ver atualização.
- Se persistir, adicionar reload da lista ao receber o evento.

## Status
Sem alteração de código. Aguardando validação.