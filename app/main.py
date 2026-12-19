from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse
import asyncio

from app.core.config import settings
from app.core.log_redaction import install_log_redaction
from app.core.exceptions import EmailAlreadyExistsError, InvalidCredentialsError, UsernameAlreadyExistsError
from app.database.database import create_db
from app.routers.user import router as user_router
from app.routers.conversation import router as conversation_router
from app.routers.message import router as message_router
from app.routers.websocket import router as websocket_router
from app.websocket.presence import presence_manager
from app.websocket.connection_manager import notification_manager
from app.routers.friendship import router as friendship_router
from app.routers.group import router as group_router
from app.routers.notification import router as notification_router
from app.routers.group_invitation import router as group_invitation_router
from app.routers.channel import router as channel_router
from app.routers.category import router as category_router
from app.routers.profile import router as profile_router
from app.routers.admin import router as admin_router
from app.routers.media import router as media_router
from app.routers.oauth import router as oauth_router
from app.models.conversation import Conversation
from app.models.conversation_participant import ConversationParticipant
from app.models.friendship import Friendship
from app.models.message import Message
from app.models.group import Group, GroupMember

@asynccontextmanager
async def lifespan(app: FastAPI):
    # Reaplica após o Uvicorn configurar o logging.
    install_log_redaction()
    await create_db()

    async def _broadcast_presence(message: dict) -> None:
        for uid, conns in list(notification_manager.connections.items()):
            for ws in list(conns):
                try:
                    await ws.send_json(message)
                except Exception:
                    pass

    presence_manager.set_broadcast_callback(_broadcast_presence)

    # Start cleanup task
    async def _cleanup_loop():
        while True:
            await asyncio.sleep(settings.WS_PRESENCE_CLEANUP_INTERVAL_SECONDS)
            try:
                await presence_manager.cleanup_stale(
                    settings.WS_PRESENCE_TIMEOUT_SECONDS
                )
            except Exception:
                pass

    import asyncio
    cleanup_task = asyncio.create_task(_cleanup_loop())

    yield

    cleanup_task.cancel()


_docs_enabled = settings.ENABLE_DOCS
app = FastAPI(lifespan=lifespan, docs_url="/docs" if _docs_enabled else None, redoc_url="/redoc" if _docs_enabled else None, openapi_url="/openapi.json" if _docs_enabled else None)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.allowed_origins_list,
    allow_credentials=True,
    allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
    allow_headers=["Authorization", "Content-Type", "Accept"],
)

from starlette.middleware.base import BaseHTTPMiddleware
from starlette.responses import Response as StarletteResponse


class SecurityHeadersMiddleware(BaseHTTPMiddleware):
    async def dispatch(self, request, call_next):
        response = await call_next(request)
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["X-Frame-Options"] = "DENY"
        response.headers["X-XSS-Protection"] = "1; mode=block"
        response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
        response.headers["Permissions-Policy"] = "camera=(), microphone=(), geolocation=()"
        return response


app.add_middleware(SecurityHeadersMiddleware)
app.include_router(user_router)
app.include_router(conversation_router)
app.include_router(message_router)
app.include_router(websocket_router)
app.include_router(friendship_router)
app.include_router(group_router)
app.include_router(notification_router)
app.include_router(group_invitation_router)
app.include_router(channel_router)
app.include_router(category_router)
app.include_router(profile_router)
app.include_router(admin_router)
app.include_router(media_router)
app.include_router(oauth_router)

# Uploads são servidos por app/routers/media.py (B2 ou disco local legado).



@app.exception_handler(InvalidCredentialsError)
async def invalid_credentials_handler(request: Request, exc: InvalidCredentialsError):
    return JSONResponse(
        status_code=401,
        content={"detail": str(exc) or "E-mail ou senha inválidos"},
    )


_GENERIC_REGISTRATION_CONFLICT = (
    "Não foi possível concluir o cadastro com os dados informados."
)


@app.exception_handler(EmailAlreadyExistsError)
async def email_already_exists_handler(
    request: Request, exc: EmailAlreadyExistsError
):
    # Mensagem genérica: não revela se o e-mail já existe.
    return JSONResponse(
        status_code=409,
        content={"detail": _GENERIC_REGISTRATION_CONFLICT},
    )


@app.exception_handler(UsernameAlreadyExistsError)
async def username_already_exists_handler(
    request: Request, exc: UsernameAlreadyExistsError
):
    # Mesma mensagem do conflito de e-mail: não permite enumerar contas.
    return JSONResponse(
        status_code=409,
        content={"detail": _GENERIC_REGISTRATION_CONFLICT},
    )

@app.exception_handler(Exception)
async def global_exception_handler(request: Request, exc: Exception):
    import logging
    logging.getLogger(__name__).error(f"Unhandled exception: {exc}", exc_info=True)
    return JSONResponse(
        status_code=500,
        content={"detail": "Erro interno do servidor"},
    )


@app.get("/health")
async def health():
    return {"status": "ok"}


@app.get("/")
async def api_ok():
    return {"msg": "api funciounando"}


import socketio
from app.socketio_server import sio

fastapi_app = app
socket_app = socketio.ASGIApp(sio, other_asgi_app=fastapi_app)
app = fastapi_app