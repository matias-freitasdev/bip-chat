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