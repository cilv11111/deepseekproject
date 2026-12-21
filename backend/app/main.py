from fastapi import FastAPI

from app.middleware import OriginGuardMiddleware
from app.routers import auth

app = FastAPI(title="AI Chat API")

app.add_middleware(OriginGuardMiddleware)
app.include_router(auth.router)


@app.get("/api/health")
async def health() -> dict:
    return {"ok": True}
