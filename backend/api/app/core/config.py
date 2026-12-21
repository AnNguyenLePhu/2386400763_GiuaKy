import warnings
from typing import Literal, Self

from pydantic import (
    EmailStr,
    HttpUrl,
    computed_field,
    field_validator,
    model_validator,
)
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        # Use top level .env file (one level above ./backend/)
        env_file="../.env",
        env_ignore_empty=True,
        extra="ignore",
    )
    API_V1_STR: str = "/api/v1"
    SECRET_KEY: str
    # 60 minutes * 24 hours * 8 days = 8 days
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 60 * 24 * 8
    FRONTEND_HOST: str = "http://localhost:5173"
    FASTAPI_ENV: Literal["development"] | None = None

    PROJECT_NAME: str
    SENTRY_DSN: HttpUrl | None = None
    # Microsoft SQL Server (pyodbc). Vi du:
    # mssql+pyodbc://@localhost\\SQLEXPRESS/ToeicExam?driver=ODBC+Driver+18+for+SQL+Server&trusted_connection=yes&TrustServerCertificate=yes
    DATABASE_URL: str

    # Ma sinh vien (kieu CHUOI, giu ca so 0 dau) dung lam tien to cho bo the (tags) trong file Word
    STUDENT_ID: str = "2386400763"
    # Thoi gian lam bai mac dinh (phut)
    EXAM_DURATION_MINUTES: int = 75
    # Vong lap nen tu thu bai het gio (tat trong test de dung dong ho gia)
    AUTO_SUBMIT_ENABLED: bool = True

    @field_validator("STUDENT_ID", mode="before")
    @classmethod
    def _check_student_id(cls, value: object) -> str:
        sid = str(value).strip()
        if not sid.isdigit():
            raise ValueError("STUDENT_ID phai la chuoi chu so (MSSV)")
        return sid

    @field_validator("DATABASE_URL", mode="before")
    @classmethod
    def _check_mssql(cls, value: str) -> str:
        database_url = str(value)
        if not database_url.startswith("mssql"):
            raise ValueError("DATABASE_URL phai la chuoi ket noi SQL Server (mssql+pyodbc://...)")
        return database_url

    SMTP_TLS: bool = True
    SMTP_SSL: bool = False
    SMTP_PORT: int = 587
    SMTP_HOST: str | None = None
    SMTP_USER: str | None = None
    SMTP_PASSWORD: str | None = None
    EMAILS_FROM_EMAIL: EmailStr | None = None
    EMAILS_FROM_NAME: str | None = None

    @model_validator(mode="after")
    def _set_default_emails_from(self) -> Self:
        if not self.EMAILS_FROM_NAME:
            self.EMAILS_FROM_NAME = self.PROJECT_NAME
        return self

    EMAIL_RESET_TOKEN_EXPIRE_HOURS: int = 48

    @computed_field  # type: ignore[prop-decorator]
    @property
    def emails_enabled(self) -> bool:
        return bool(self.SMTP_HOST and self.EMAILS_FROM_EMAIL)

    EMAIL_TEST_USER: EmailStr = "test@example.com"
    FIRST_SUPERUSER: EmailStr
    FIRST_SUPERUSER_PASSWORD: str

    def _check_default_secret(self, var_name: str, value: str | None) -> None:
        if value == "changethis":
            message = (
                f'The value of {var_name} is "changethis", '
                "for security, please change it, at least for deployments."
            )
            if self.FASTAPI_ENV == "development":
                warnings.warn(message, stacklevel=1)
            else:
                raise ValueError(message)

    @model_validator(mode="after")
    def _enforce_non_default_secrets(self) -> Self:
        self._check_default_secret("SECRET_KEY", self.SECRET_KEY)
        self._check_default_secret(
            "FIRST_SUPERUSER_PASSWORD", self.FIRST_SUPERUSER_PASSWORD
        )

        return self


settings = Settings()  # type: ignore
