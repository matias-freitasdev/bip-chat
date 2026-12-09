"""Testes de concorrência do hashing de senha.

Argon2 é CPU-bound; ele deve rodar fora do event loop para não bloquear
WebSockets, heartbeats e outras requisições durante login/registro.
"""

import asyncio

from app.core.security import get_password_hash, verify_password


async def test_password_hashing_does_not_block_event_loop():
    ticks = 0

    async def ticker():
        nonlocal ticks
        while True:
            await asyncio.sleep(0.005)
            ticks += 1

    task = asyncio.create_task(ticker())
    await asyncio.sleep(0)  # deixa o ticker iniciar

    hashed = await get_password_hash('Str0ng!Pass')

    task.cancel()
    try:
        await task
    except asyncio.CancelledError:
        pass

    assert ticks >= 5, f'event loop bloqueado durante o hash (ticks={ticks})'
    assert await verify_password('Str0ng!Pass', hashed) is True
    assert await verify_password('senha-errada', hashed) is False
