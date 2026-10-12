from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from . import config
from .database import Base, SessionLocal, engine
from .routers import api, ws
from .seed import seed


@asynccontextmanager
async def lifespan(_: FastAPI):
    Base.metadata.create_all(engine)
    with SessionLocal() as db:
        seed(db)
    yield


app = FastAPI(
    title="TrustCircle Scam Detection Core Server",
    version=config.APP_VERSION,
    description="Fast-Path Detection & Llama-3-Taiwan-70B Multi-Agent XAI Forensics",
    lifespan=lifespan,
)
app.add_middleware(CORSMiddleware, allow_origins=config.CORS_ORIGINS,
                   allow_methods=["*"], allow_headers=["*"])
app.include_router(api.router)
app.include_router(ws.router)


@app.get("/health")
def health():
    return {"status": "ok", "version": config.APP_VERSION}
