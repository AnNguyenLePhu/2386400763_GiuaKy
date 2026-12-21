"""Tao 2 tai khoan demo (chay lai nhieu lan khong sao):
  - Giang vien (superuser): FIRST_SUPERUSER / FIRST_SUPERUSER_PASSWORD trong .env
  - Sinh vien: DEMO_STUDENT_EMAIL / DEMO_STUDENT_PASSWORD (can dat bien moi truong DEMO_STUDENT_PASSWORD)

    cd backend\\api ; $env:PYTHONPATH='.' ; ..\\.venv\\Scripts\\python.exe scripts\\seed_demo_users.py
Khong tao de thi: de thi phai duoc giang vien upload qua website.
"""

import os

from sqlmodel import Session, select

from app import crud
from app.core.config import settings
from app.core.db import engine, init_db
from app.models import User, UserCreate

STUDENT_EMAIL = os.environ.get("DEMO_STUDENT_EMAIL", "sv01@toeic.edu.vn")
STUDENT_PASSWORD = os.environ["DEMO_STUDENT_PASSWORD"]

with Session(engine) as session:
    init_db(session)  # tao giang vien tu .env neu chua co
    print("Giang vien:", settings.FIRST_SUPERUSER)
    if session.exec(select(User).where(User.email == STUDENT_EMAIL)).first():
        print("Sinh vien da ton tai:", STUDENT_EMAIL)
    else:
        crud.create_user(session=session, user_create=UserCreate(
            email=STUDENT_EMAIL, password=STUDENT_PASSWORD, full_name="Sinh Viên 01", is_superuser=False))
        print("Da tao sinh vien:", STUDENT_EMAIL)
    print("Database:", engine.url.database)
