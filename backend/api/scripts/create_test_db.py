"""Tao (lai) database SQL Server SACH dung cho kiem thu, KHONG dung toi database cua nguoi dung.

Cach dung (Windows PowerShell, tu thu muc backend/api):
    ..\\.venv\\Scripts\\python.exe scripts\\create_test_db.py            # tao ToeicExam_Test
    ..\\.venv\\Scripts\\python.exe scripts\\create_test_db.py TenKhac

Doc DATABASE_URL trong .env de lay may chu / driver / cach xac thuc, chi thay ten database.
Tu choi xoa database neu ten khong ket thuc bang "_Test".
"""

import sys

import pyodbc
from sqlalchemy.engine import make_url

from app.core.config import settings


def main() -> None:
    name = sys.argv[1] if len(sys.argv) > 1 else "ToeicExam_Test"
    if not name.endswith("_Test"):
        raise SystemExit("Ten database thu nghiem phai ket thuc bang _Test")
    url = make_url(settings.DATABASE_URL)
    q = dict(url.query)
    host = url.host or "localhost"
    server = f"{host},{url.port}" if url.port else host
    parts = [f"DRIVER={{{q.get('driver', 'ODBC Driver 18 for SQL Server')}}}", f"SERVER={server}"]
    if url.username:
        parts += [f"UID={url.username}", f"PWD={url.password}"]
    else:
        parts.append("Trusted_Connection=yes")
    parts.append(f"TrustServerCertificate={q.get('TrustServerCertificate', 'yes')}")
    conn = pyodbc.connect(";".join(parts), autocommit=True)
    conn.execute(
        f"IF DB_ID(N'{name}') IS NOT NULL BEGIN "
        f"ALTER DATABASE [{name}] SET SINGLE_USER WITH ROLLBACK IMMEDIATE; DROP DATABASE [{name}] END"
    )
    conn.execute(f"CREATE DATABASE [{name}]")
    print(f"Da tao database sach: {name}")
    print(url.set(database=name).render_as_string(hide_password=True))


if __name__ == "__main__":
    main()
