import os
from pydantic import BaseModel
from dotenv import load_dotenv

load_dotenv()

class Settings(BaseModel):
    APP_NAME: str = os.getenv("APP_NAME", "Antilavado API")
    APP_ENV: str = os.getenv("APP_ENV", "dev")
    APP_DEBUG: bool = os.getenv("APP_DEBUG", "true").lower() == "true"
    APP_HOST: str = os.getenv("APP_HOST", "0.0.0.0")
    APP_PORT: int = int(os.getenv("APP_PORT", "8000"))

    CORS_ALLOW_ORIGINS: list[str] = (
        os.getenv("CORS_ALLOW_ORIGINS", "http://127.0.0.1:3000,http://localhost:3000")
        .split(",")
    )

    DATABASE_URL: str = os.getenv("DATABASE_URL")

    JWT_ALG: str = os.getenv("JWT_ALG", "HS256")
    JWT_SECRET: str | None = os.getenv("JWT_SECRET")
    JWT_PRIVATE_KEY: str | None = os.getenv("JWT_PRIVATE_KEY")  # PEM (RS256)
    JWT_PUBLIC_KEY: str | None = os.getenv("JWT_PUBLIC_KEY")    # PEM (RS256)
    JWT_EXPIRE_MINUTES: int = int(os.getenv("JWT_EXPIRE_MINUTES", "60"))

    COOKIE_DOMAIN: str | None = os.getenv("COOKIE_DOMAIN")
    COOKIE_SECURE: bool = os.getenv("COOKIE_SECURE", "false").lower() == "true"
    COOKIE_SAMESITE: str = os.getenv("COOKIE_SAMESITE", "lax").lower()  # lax|strict|none

    # app/core/config.py (añade al final de Settings)
    UPLOAD_ROOT: str = os.getenv("UPLOAD_ROOT", "./uploads")
    UPLOAD_MAX_BYTES: int = int(os.getenv("UPLOAD_MAX_BYTES", "26214400"))  # 25MB por default


settings = Settings()
