import os
import dj_database_url
from dotenv import load_dotenv
from pathlib import Path
from urllib.parse import parse_qs, unquote, urlparse

BASE_DIR = Path(__file__).resolve().parent.parent
load_dotenv(os.path.join(BASE_DIR, '.env'))

SECRET_KEY = os.getenv("DJANGO_SECRET_KEY", "dev-only-secret-key")
DEBUG = os.getenv("DJANGO_DEBUG", "true").lower() == "true"

ALLOWED_HOSTS = [h.strip() for h in os.getenv("DJANGO_ALLOWED_HOSTS", "localhost,127.0.0.1").split(",") if h.strip()]


INSTALLED_APPS = [
    "daphne",
    "channels",
    "django.contrib.admin",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
    "rest_framework",
    "graphene_django",
    "corsheaders",
    "services.bills",
]

MIDDLEWARE = [
    "corsheaders.middleware.CorsMiddleware",
    "django.middleware.security.SecurityMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
]

ROOT_URLCONF = "config.urls"

TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "DIRS": [],
        "APP_DIRS": True,
        "OPTIONS": {
            "context_processors": [
                "django.template.context_processors.request",
                "django.contrib.auth.context_processors.auth",
                "django.contrib.messages.context_processors.messages",
            ],
        },
    },
]

WSGI_APPLICATION = "config.wsgi.application"
ASGI_APPLICATION = "config.asgi.application"


def _database_from_url() -> dict | None:
    database_url = os.getenv("DATABASE_URL")
    if not database_url:
        return None

    parsed = urlparse(database_url)
    if parsed.scheme not in {"postgres", "postgresql", "pgsql"}:
        raise ValueError("DATABASE_URL must use a postgres scheme")

    options = {}
    query_params = parse_qs(parsed.query)
    if "sslmode" in query_params:
        options["sslmode"] = query_params["sslmode"][0]

    config = {
        "ENGINE": "django.db.backends.postgresql",
        "NAME": parsed.path.lstrip("/"),
        "USER": unquote(parsed.username or ""),
        "PASSWORD": unquote(parsed.password or ""),
        "HOST": parsed.hostname or "localhost",
        "PORT": str(parsed.port or 5432),
    }
    if options:
        config["OPTIONS"] = options
    return config


def _database_from_pg_env() -> dict:
    return {
        "ENGINE": "django.db.backends.postgresql",
        "NAME": os.getenv("PGDATABASE") or os.getenv("POSTGRES_DB") or "postgres",
        "USER": os.getenv("PGUSER") or os.getenv("POSTGRES_USER") or "postgres",
        "PASSWORD": os.getenv("PGPASSWORD") or os.getenv("POSTGRES_PASSWORD") or "postgres",
        "HOST": os.getenv("PGHOST") or "localhost",
        "PORT": os.getenv("PGPORT") or "5432",
    }


DATABASES = {
    'default': dj_database_url.config(default=os.environ.get('DATABASE_URL'))
}

LANGUAGE_CODE = "en-us"
TIME_ZONE = "UTC"
USE_I18N = True
USE_TZ = True

STATIC_URL = "static/"
MEDIA_URL = "/media/"
MEDIA_ROOT = BASE_DIR / "media"
DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"

CORS_ALLOWED_ORIGINS = [
    "http://localhost:3000",
    "http://127.0.0.1:3000",
    "http://localhost:5173",
    "http://127.0.0.1:5173",
]

GRAPHENE = {
    "SCHEMA": "services.bills.graphql.schema.schema",
}

CHANNEL_LAYERS = {
    "default": {
        "BACKEND": "channels_redis.core.RedisChannelLayer",
        "CONFIG": {
            "hosts": [(
                os.getenv("REDIS_HOST", "localhost"),
                int(os.getenv("REDIS_PORT", 6379)),
            )],
        },
    },
}

CORS_ALLOW_ALL_ORIGINS = DEBUG

AUTO_START_RECEIPT_WORKER = os.getenv("AUTO_START_RECEIPT_WORKER", "false").lower() == "true"

OCR_PROVIDER = os.getenv("OCR_PROVIDER", "mock").strip().lower()
OCR_TIMEOUT_SECONDS = int(os.getenv("OCR_TIMEOUT_SECONDS", "60"))
OCR_NODE_BINARY = os.getenv("OCR_NODE_BINARY", "node").strip()
OCR_TESSERACT_LANG = os.getenv("OCR_TESSERACT_LANG", "eng").strip()
