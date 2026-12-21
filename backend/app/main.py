from contextlib import asynccontextmanager

from fastapi import FastAPI

from app.deps import close_redis, init_redis
from app.middleware import OriginGuardMiddleware
from app.routers import auth, chat, conversations, invites, quota


@asynccontextmanager
async def lifespan(app: FastAPI):
    app.state.redis = init_redis()
    try:
        yield
    finally:
        await close_redis()


app = FastAPI(title="AI Chat API", lifespan=lifespan)

app.add_middleware(OriginGuardMiddleware)
app.include_router(auth.router)
app.include_router(quota.router)
app.include_router(conversations.router)
app.include_router(chat.router)
app.include_router(invites.router)


@app.get("/api/health")
async def health() -> dict:
    return {"ok": True}
