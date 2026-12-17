import os
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent

SECRET_KEY = "dev-only-key-for-school-report"
DEBUG = True

codespace_name = os.environ.get("CODESPACE_NAME")
codespaces_domain = os.environ.get("GITHUB_CODESPACES_PORT_FORWARDING_DOMAIN")
codespace_host = (
    f"{codespace_name}-8000.{codespaces_domain}"
    if codespace_name and codespaces_domain
    else None
)

allowed_hosts = os.environ.get("DJANGO_ALLOWED_HOSTS")
ALLOWED_HOSTS = (
    [host.strip() for host in allowed_hosts.split(",") if host.strip()]
    if allowed_hosts
    else ["localhost", "127.0.0.1", "0.0.0.0"]
)
if codespace_host and not allowed_hosts:
    ALLOWED_HOSTS.append(codespace_host)

CODESPACE_NAME = os.environ.get("CODESPACE_NAME")  # 只有 Codespaces 內才有值

if CODESPACE_NAME:
    domain = os.environ["GITHUB_CODESPACES_PORT_FORWARDING_DOMAIN"]
    CSRF_TRUSTED_ORIGINS = [
        f"https://{CODESPACE_NAME}-8000.{domain}",  # 8000 要和 runserver 的 port 一致
        "https://localhost:8000",
        "http://localhost:8000",
    ]

if codespace_host:
    CSRF_TRUSTED_ORIGINS.append(f"https://{codespace_host}")
    CSRF_TRUSTED_ORIGINS.append("https://localhost:8000")

CSRF_FAILURE_VIEW = "config.debug_cookie.csrf_failure"

INSTALLED_APPS = [
    "django.contrib.admin",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
    "erp",
]

MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "config.debug_cookie.CookieDebugMiddleware",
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
                "erp.context.nav",
            ],
        },
    },
]

WSGI_APPLICATION = "config.wsgi.application"

# 資料庫：Django 內建 SQLite，檔案為專案根目錄的 db.sqlite3
DATABASES = {
    "default": {
        "ENGINE": "django.db.backends.sqlite3",
        "NAME": BASE_DIR / "db.sqlite3",
    }
}

LANGUAGE_CODE = "zh-hant"
TIME_ZONE = "Asia/Taipei"
USE_I18N = True
USE_TZ = True

LOGIN_URL = "login"
LOGIN_REDIRECT_URL = "pos"
LOGOUT_REDIRECT_URL = "login"

STATIC_URL = "static/"
DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"
