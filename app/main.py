from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
import os

from app.core.exceptions import EmailAlreadyExistsError, InvalidCredentialsError, UsernameAlreadyExistsError
from app.database.database import create_db
from app.routers.user import router as user_router
from app.routers.conversation import router as conversation_router
from app.routers.message import router as message_router
from app.routers.websocket import router as websocket_router
from app.routers.friendship import router as friendship_router
from app.routers.group import router as group_router
from app.routers.notification import router as notification_router
from app.routers.group_invitation import router as group_invitation_router
from app.routers.channel import router as channel_router
from app.routers.category import router as category_router
from app.routers.profile import router as profile_router
from app.models.conversation import Conversation
from app.models.conversation_participant import ConversationParticipant
from app.models.friendship import Friendship
from app.models.message import Message
from app.models.group import Group, GroupMember

@asynccontextmanager
async def lifespan(app: FastAPI):
    await create_db()
    yield


app = FastAPI(lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:8080", "http://127.0.0.1:8080"],
    allow_credentials=True,
    allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
    allow_headers=["Authorization", "Content-Type", "Accept"],
)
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

# Arquivos estáticos de upload (avatar e banner)
app.mount("/uploads", StaticFiles(directory="uploads"), name="uploads")


@app.exception_handler(InvalidCredentialsError)
async def invalid_credentials_handler(request: Request, exc: InvalidCredentialsError):
    return JSONResponse(
        status_code=401,
        content={"detail": str(exc) or "E-mail ou senha inválidos"},
    )


@app.exception_handler(EmailAlreadyExistsError)
async def email_already_exists_handler(
    request: Request, exc: EmailAlreadyExistsError
):
    return JSONResponse(
        status_code=409,
        content={"detail": str(exc) or "E-mail já cadastrado"},
    )


@app.exception_handler(UsernameAlreadyExistsError)
async def username_already_exists_handler(
    request: Request, exc: UsernameAlreadyExistsError
):
    return JSONResponse(
        status_code=409,
        content={"detail": str(exc) or "Usuário já existe"},
    )


@app.get("/health")
async def health():
    return {"status": "ok"}


@app.get("/")
async def api_ok():
    return {"msg": "api funciounando"}


@app.get("/chat", response_class=FileResponse)
async def chat_ui():
    return FileResponse(os.path.join(os.path.dirname(__file__), "..", "veja.html"))