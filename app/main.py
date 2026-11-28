from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse

from app.core.exceptions import EmailAlreadyExistsError, InvalidCredentialsError
from app.database.database import create_db
from app.routers.user import router as user_router
from app.routers.conversation import router as conversation_router
from app.routers.websocket import router as websocket_router


@asynccontextmanager
async def lifespan(app: FastAPI):
    await create_db()
    yield


app = FastAPI(lifespan=lifespan)
app.include_router(user_router)
app.include_router(conversation_router)
app.include_router(websocket_router)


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


@app.get("/health")
async def health():
    return {"status": "ok"}


@app.get("/")
async def api_ok():
    return {"msg": "api funciounando"}