"""Cau hinh kiem thu: LUON chay tren database SQL Server thu nghiem rieng (mac dinh ToeicExam_Test).

- DATABASE_URL trong .env chi duoc dung de lay may chu / driver; ten database bi thay bang
  TEST_DATABASE_NAME (phai ket thuc bang "_Test"), nen test khong bao gio ghi vao ToeicExam.
- Moi lan chay: xoa + tao lai database thu nghiem, chay `alembic upgrade head` (kiem tra migration tu DB sach).
- Vong lap tu thu nen bi tat; test dung dong ho gia (tham so now=...).
"""

import os
from collections.abc import Generator
from pathlib import Path

from sqlalchemy.engine import make_url

API_DIR = Path(__file__).resolve().parents[1]
TEST_DB = os.environ.get("TEST_DATABASE_NAME", "ToeicExam_Test")
if not TEST_DB.endswith("_Test"):
    raise RuntimeError("TEST_DATABASE_NAME phai ket thuc bang _Test")


def _base_url() -> str:
    url = os.environ.get("DATABASE_URL")
    if not url:
        env = API_DIR.parent / ".env"
        for line in env.read_text(encoding="utf-8").splitlines():
            if line.startswith("DATABASE_URL="):
                url = line.split("=", 1)[1].strip()
    assert url, "Thieu DATABASE_URL"
    return url


os.environ["DATABASE_URL"] = make_url(_base_url()).set(database=TEST_DB).render_as_string(hide_password=False)
os.environ["AUTO_SUBMIT_ENABLED"] = "false"

import pytest  # noqa: E402
from alembic import command  # noqa: E402
from alembic.config import Config  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402
from sqlmodel import Session  # noqa: E402

from app.core.config import settings  # noqa: E402
from app.core.db import engine, init_db  # noqa: E402
from tests.utils.user import authentication_token_from_email  # noqa: E402
from tests.utils.utils import get_superuser_token_headers  # noqa: E402

assert engine.url.database == TEST_DB, f"Tu choi chay test tren database {engine.url.database}"


def _recreate_test_db() -> None:
    import pyodbc

    url = engine.url
    q = dict(url.query)
    host = url.host or "localhost"
    server = f"{host},{url.port}" if url.port else host
    parts = [f"DRIVER={{{q.get('driver', 'ODBC Driver 18 for SQL Server')}}}", f"SERVER={server}",
             f"TrustServerCertificate={q.get('TrustServerCertificate', 'yes')}"]
    parts += [f"UID={url.username}", f"PWD={url.password}"] if url.username else ["Trusted_Connection=yes"]
    engine.dispose()
    conn = pyodbc.connect(";".join(parts), autocommit=True)
    conn.execute(
        f"IF DB_ID(N'{TEST_DB}') IS NOT NULL BEGIN "
        f"ALTER DATABASE [{TEST_DB}] SET SINGLE_USER WITH ROLLBACK IMMEDIATE; DROP DATABASE [{TEST_DB}] END"
    )
    conn.execute(f"CREATE DATABASE [{TEST_DB}]")
    conn.close()


@pytest.fixture(scope="session", autouse=True)
def db() -> Generator[Session]:
    _recreate_test_db()
    cfg = Config(str(API_DIR / "alembic.ini"))
    cfg.set_main_option("script_location", str(API_DIR / "app" / "alembic"))
    command.upgrade(cfg, "head")
    with Session(engine) as session:
        init_db(session)
        yield session
    # Database thu nghiem duoc tao lai o lan chay sau; khong xoa du lieu o day.


@pytest.fixture(scope="module")
def client() -> Generator[TestClient]:
    with TestClient(app_module().app) as c:
        yield c


def app_module():  # import tre de bien moi truong da duoc dat
    import app.main

    return app.main


@pytest.fixture(scope="module")
def superuser_token_headers(client: TestClient) -> dict[str, str]:
    return get_superuser_token_headers(client)


@pytest.fixture(scope="module")
def normal_user_token_headers(client: TestClient, db: Session) -> dict[str, str]:
    return authentication_token_from_email(client=client, email=settings.EMAIL_TEST_USER, db=db)
