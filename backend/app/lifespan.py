from redis.asyncio import Redis
import httpx
from contextlib import asynccontextmanager
from .database import init_db, ensure_file_security_schema
from fastapi import FastAPI


@asynccontextmanager
async def life(app: FastAPI):
    app.state.redis = Redis(host="localhost", port=6379)
    app.state.http_client = httpx.AsyncClient()
    init_db()
    ensure_file_security_schema()
    yield
    await app.state.http_client.aclose()
    await app.state.redis.aclose()
