from fastapi import APIRouter

from app.api.routes import (
    admin_exams,
    login,
    private,
    student_exams,
    users,
    utils,
)
from app.core.config import settings

api_router = APIRouter()
api_router.include_router(login.router)
api_router.include_router(users.router)
api_router.include_router(utils.router)
api_router.include_router(admin_exams.router)
api_router.include_router(student_exams.router)


if settings.FASTAPI_ENV == "development":
    api_router.include_router(private.router)
