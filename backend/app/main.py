from fastapi import FastAPI

app = FastAPI(title="AI Chat API")


@app.get("/api/health")
async def health() -> dict:
    return {"ok": True}
