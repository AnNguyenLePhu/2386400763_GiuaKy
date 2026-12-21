import asyncio
import contextlib
import logging
from collections.abc import AsyncIterator
from pathlib import Path

import sentry_sdk
from fastapi import FastAPI
from fastapi.routing import APIRoute
from fastapi.staticfiles import StaticFiles
from sqlmodel import Session
from starlette.middleware.cors import CORSMiddleware

from app.api.main import api_router
from app.core.config import settings
from app.core.db import engine
from app.exam_service import MEDIA_ROOT, finalize_expired_attempts

FRONTEND_DIR = Path(__file__).parent / "frontend"
AUTO_SUBMIT_INTERVAL_SECONDS = 15
logger = logging.getLogger("toeic.auto_submit")


def custom_generate_unique_id(route: APIRoute) -> str:
    return f"{route.tags[0]}-{route.name}"


def _finalize_once() -> int:
    with Session(engine) as session:
        return finalize_expired_attempts(session)


async def _auto_submit_loop() -> None:
    """Server tu thu bai da het gio, ke ca khi app sinh vien da dong."""
    while True:
        try:
            n = await asyncio.to_thread(_finalize_once)
            if n:
                logger.info("Tu dong thu %d bai het gio", n)
        except Exception:  # khong de vong lap chet vi loi tam thoi cua CSDL
            logger.exception("Loi khi tu dong thu bai")
        await asyncio.sleep(AUTO_SUBMIT_INTERVAL_SECONDS)


@contextlib.asynccontextmanager
async def lifespan(_: FastAPI) -> AsyncIterator[None]:
    task = asyncio.create_task(_auto_submit_loop()) if settings.AUTO_SUBMIT_ENABLED else None
    yield
    if task:
        task.cancel()
        with contextlib.suppress(asyncio.CancelledError):
            await task


if settings.SENTRY_DSN and settings.FASTAPI_ENV != "development":
    sentry_sdk.init(dsn=str(settings.SENTRY_DSN), enable_tracing=True)

app = FastAPI(
    title=settings.PROJECT_NAME,
    openapi_url=f"{settings.API_V1_STR}/openapi.json",
    generate_unique_id_function=custom_generate_unique_id,
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=[settings.FRONTEND_HOST],
    # Khi phat trien: cho phep moi cong localhost (web giang vien Vite, app Flutter chay tren web)
    allow_origin_regex=r"http://(localhost|127\.0\.0\.1)(:\d+)?"
    if settings.FASTAPI_ENV == "development"
    else None,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(api_router, prefix=settings.API_V1_STR)
# Hinh anh tach tu file Word khi import
MEDIA_ROOT.mkdir(parents=True, exist_ok=True)
app.mount("/media", StaticFiles(directory=MEDIA_ROOT), name="media")
# Web giang vien da build (npm run build) duoc phuc vu tai "/"
if FRONTEND_DIR.is_dir():
    app.frontend("/", directory=FRONTEND_DIR)
