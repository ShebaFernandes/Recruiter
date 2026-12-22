import json
import os
import sys
import warnings
from datetime import date
from decimal import Decimal
from pathlib import Path
from urllib.parse import urlsplit

import dj_database_url
from botocore.config import Config
from django.core.exceptions import ImproperlyConfigured

BASE_DIR = Path(__file__).resolve().parent.parent


def _load_local_env(path):
    """Load simple local dotenv values without executing them or overriding the shell."""
    try:
        lines = path.read_text(encoding="utf-8").splitlines()
    except OSError:
        return
    for raw_line in lines:
        line = raw_line.strip()
        if not line or line.startswith("#"):
            continue
        if line.startswith("export "):
            line = line[7:].lstrip()
        key, separator, value = line.partition("=")
        key = key.strip()
        if (
            not separator
            or not key
            or key[0].isdigit()
            or not key.replace("_", "").isalnum()
        ):
            continue
        value = value.strip()
        if len(value) >= 2 and value[0] == value[-1] and value[0] in {'"', "'"}:
            value = value[1:-1]
        os.environ.setdefault(key, value)


_testing_boot = "pytest" in sys.modules or os.getenv("TESTING", "false").lower() == "true"
_explicit_app_env = os.getenv("APP_ENV", "").lower()
if not _testing_boot and _explicit_app_env not in {"staging", "production"}:
    _load_local_env(BASE_DIR.parent / ".env")

SECRET_KEY = os.getenv("DJANGO_SECRET_KEY", "enter-local-development-key")
DEBUG = os.getenv("DEBUG", "true").lower() == "true"
TESTING = "pytest" in sys.modules or os.getenv("TESTING", "false").lower() == "true"
APP_ENV = os.getenv("APP_ENV", "local" if DEBUG else "production").lower()
ACCOUNT_RECOVERY_QUARANTINE = os.getenv("ACCOUNT_RECOVERY_QUARANTINE", "false").lower() == "true"
if APP_ENV not in {"local", "test", "staging", "production"}:
    raise ImproperlyConfigured("APP_ENV must be local, test, staging, or production.")
if APP_ENV in {"staging", "production"} and (DEBUG or TESTING):
    raise ImproperlyConfigured("Staging and production must disable DEBUG and TESTING.")
if os.getenv("EXPOSE_LOCAL_EMAIL_LINKS", "false").lower() == "true" and (
    not DEBUG or APP_ENV not in {"local", "test"}
):
    raise ImproperlyConfigured("Local email shortcuts are forbidden outside local/test DEBUG mode.")


def env_list(name, default=""):
    return [item.strip() for item in os.getenv(name, default).split(",") if item.strip()]


def secret_value(name, file_name):
    """Read a secret from a mounted file without exposing it in container metadata."""
    path = os.getenv(file_name, "").strip()
    if not path:
        return os.getenv(name, "")
    try:
        return Path(path).read_text(encoding="utf-8").strip()
    except OSError as error:
        message = f"Unable to read configured secret file: {file_name}."
        raise ImproperlyConfigured(message) from error


def _resume_ai_config_error(message):
    """Crash the worker on bad AI config; auto-disable AI on web/admin services.

    Set RESUME_AI_REQUIRED=true only on the worker container so it fails fast
    on incomplete configuration rather than silently falling back.
    """
    global RESUME_AI_ENABLED  # noqa: PLW0603
    if RESUME_AI_REQUIRED:
        raise ImproperlyConfigured(message)
    warnings.warn(f"Resume AI auto-disabled at startup: {message}", RuntimeWarning, stacklevel=2)
    RESUME_AI_ENABLED = False


ALLOWED_HOSTS = env_list("ALLOWED_HOSTS", "127.0.0.1,localhost,testserver")

INSTALLED_APPS = [
    "django.contrib.admin",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
    "whitenoise.runserver_nostatic",
    "corsheaders",
    "rest_framework",
    "rest_framework.authtoken",
    "talent",
]

MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "talent.google_middleware.GoogleOAuthPrivacyMiddleware",
    "talent.legal_middleware.LocalLegalPreviewMiddleware",
    "talent.launch_controls.LaunchControlMiddleware",
    "whitenoise.middleware.WhiteNoiseMiddleware",
    "corsheaders.middleware.CorsMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "talent.workspace_middleware.StaffWorkspaceMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
]

ROOT_URLCONF = "config.urls"
TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "DIRS": [BASE_DIR / "templates"],
        "APP_DIRS": True,
        "OPTIONS": {
            "context_processors": [
                "django.template.context_processors.request",
                "django.contrib.auth.context_processors.auth",
                "django.contrib.messages.context_processors.messages",
            ]
        },
    }
]
WSGI_APPLICATION = "config.wsgi.application"

DATABASES = {
    "default": dj_database_url.config(
        default=f"sqlite:///{BASE_DIR / 'db.sqlite3'}",
        conn_max_age=60,
        conn_health_checks=True,
    )
}

AUTH_PASSWORD_VALIDATORS = [
    {"NAME": "django.contrib.auth.password_validation.UserAttributeSimilarityValidator"},
    {"NAME": "django.contrib.auth.password_validation.MinimumLengthValidator"},
    {"NAME": "django.contrib.auth.password_validation.CommonPasswordValidator"},
    {"NAME": "django.contrib.auth.password_validation.NumericPasswordValidator"},
]



LANGUAGE_CODE = "en-us"
TIME_ZONE = "Asia/Kolkata"
USE_I18N = True
USE_TZ = True


STATIC_URL = "static/"
STATIC_ROOT = BASE_DIR / "staticfiles"
STORAGES = {
    "default": {"BACKEND": "django.core.files.storage.FileSystemStorage"},
    "staticfiles": {"BACKEND": "whitenoise.storage.CompressedManifestStaticFilesStorage"},
}
MEDIA_URL = "/media/"
MEDIA_ROOT = Path(os.getenv("MEDIA_ROOT", str(BASE_DIR / "media")))
DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"
FILE_UPLOAD_PERMISSIONS = 0o600
CORS_ALLOWED_ORIGINS = env_list(
    "CORS_ALLOWED_ORIGINS", "http://127.0.0.1:5174,http://localhost:5174"
)
CSRF_TRUSTED_ORIGINS = env_list(
    "CSRF_TRUSTED_ORIGINS", "http://127.0.0.1:5174,http://localhost:5174"
)
PRIVATE_ADMIN_ORIGIN = os.getenv("PRIVATE_ADMIN_ORIGIN", "").strip()
# The shared local UI runs on 5174; never add development origins in production.
if DEBUG and APP_ENV == "local" and not _testing_boot:
    for local_origin in ("http://localhost:5174", "http://127.0.0.1:5174"):
        if local_origin not in CSRF_TRUSTED_ORIGINS:
            CSRF_TRUSTED_ORIGINS.append(local_origin)
        if local_origin not in CORS_ALLOWED_ORIGINS:
            CORS_ALLOWED_ORIGINS.append(local_origin)

if PRIVATE_ADMIN_ORIGIN and PRIVATE_ADMIN_ORIGIN not in CSRF_TRUSTED_ORIGINS:
    CSRF_TRUSTED_ORIGINS.append(PRIVATE_ADMIN_ORIGIN)
FRONTEND_URL = os.getenv("FRONTEND_URL", "http://127.0.0.1:5174")
CORS_ALLOW_CREDENTIALS = True
AUTH_COOKIE_NAME = os.getenv("AUTH_COOKIE_NAME", "enter_session")
AUTH_COOKIE_SAMESITE = os.getenv("AUTH_COOKIE_SAMESITE", "Lax")
AUTH_COOKIE_DOMAIN = os.getenv("AUTH_COOKIE_DOMAIN") or None
AUTH_COOKIE_SECURE = os.getenv("AUTH_COOKIE_SECURE", "false" if DEBUG else "true").lower() == "true"
RATE_LIMIT_TRUST_X_FORWARDED_FOR = (
    os.getenv("RATE_LIMIT_TRUST_X_FORWARDED_FOR", "false").lower() == "true"
)

if os.getenv("AWS_STORAGE_BUCKET_NAME"):
    STORAGES["default"] = {
        "BACKEND": "storages.backends.s3.S3Storage",
        "OPTIONS": {
            "default_acl": None,
            "querystring_auth": True,
            "object_parameters": {"ServerSideEncryption": "AES256"},
        },
    }
    AWS_STORAGE_BUCKET_NAME = os.environ["AWS_STORAGE_BUCKET_NAME"]
    AWS_S3_REGION_NAME = os.getenv("AWS_S3_REGION_NAME", "auto")
    AWS_S3_ENDPOINT_URL = os.getenv("AWS_S3_ENDPOINT_URL") or None
    AWS_ACCESS_KEY_ID = os.getenv("AWS_ACCESS_KEY_ID")
    AWS_SECRET_ACCESS_KEY = os.getenv("AWS_SECRET_ACCESS_KEY")
    AWS_DEFAULT_ACL = None
    AWS_QUERYSTRING_AUTH = True
    AWS_QUERYSTRING_EXPIRE = 300
    AWS_S3_FILE_OVERWRITE = False
    AWS_S3_CLIENT_CONFIG = Config(
        connect_timeout=3, read_timeout=15,
        retries={"max_attempts": 2, "mode": "standard"},
    )

if not DEBUG and not os.getenv("AWS_STORAGE_BUCKET_NAME"):
    raise ImproperlyConfigured(
        "Production resume storage requires AWS_STORAGE_BUCKET_NAME and private S3 credentials."
    )

if not DEBUG:
    required_production_variables = [
        "DJANGO_SECRET_KEY",
        "DATABASE_URL",
        "ALLOWED_HOSTS",
        "CORS_ALLOWED_ORIGINS",
        "CSRF_TRUSTED_ORIGINS",
        "FRONTEND_URL",
        "AWS_STORAGE_BUCKET_NAME",
        "AWS_S3_REGION_NAME",
    ]
    missing_production_variables = [
        name for name in required_production_variables if not os.getenv(name)
    ]
    if missing_production_variables:
        raise ImproperlyConfigured(
            "Production configuration is missing: "
            + ", ".join(missing_production_variables)
        )
    if SECRET_KEY == "enter-local-development-key" or len(SECRET_KEY) < 50:
        raise ImproperlyConfigured(
            "Production DJANGO_SECRET_KEY must be explicitly configured "
            "with at least 50 characters."
        )
    if not AUTH_COOKIE_SECURE:
        raise ImproperlyConfigured("Production authentication cookies must be Secure.")
    if AUTH_COOKIE_SAMESITE not in {"Lax", "Strict", "None"}:
        raise ImproperlyConfigured("AUTH_COOKIE_SAMESITE must be Lax, Strict, or None.")
    public_origins = [*CORS_ALLOWED_ORIGINS, *CSRF_TRUSTED_ORIGINS, FRONTEND_URL]
    if any(not origin.startswith("https://") for origin in public_origins):
        raise ImproperlyConfigured("Production frontend, CORS, and CSRF origins must use HTTPS.")
    if any("*" in host or host.startswith(".") for host in ALLOWED_HOSTS):
        raise ImproperlyConfigured("Production ALLOWED_HOSTS must contain exact host names.")
    for origin in public_origins:
        parsed = urlsplit(origin)
        if (not parsed.hostname or parsed.username or parsed.password or "*" in origin
                or parsed.path not in {"", "/"} or parsed.query or parsed.fragment):
            raise ImproperlyConfigured("Production origins must be exact HTTPS origins.")
    if DATABASES["default"]["ENGINE"] != "django.db.backends.postgresql":
        raise ImproperlyConfigured("Production requires PostgreSQL.")

RESUME_QUEUE_BACKEND = os.getenv("RESUME_QUEUE_BACKEND", "database")
RESUME_SQS_QUEUE_URL = os.getenv("RESUME_SQS_QUEUE_URL", "")
AWS_SQS_REGION_NAME = os.getenv("AWS_SQS_REGION_NAME", os.getenv("AWS_S3_REGION_NAME", "auto"))
AWS_SQS_ENDPOINT_URL = os.getenv("AWS_SQS_ENDPOINT_URL", "")
RESUME_JOB_MAX_ATTEMPTS = int(os.getenv("RESUME_JOB_MAX_ATTEMPTS", "3"))
RESUME_RETRY_BASE_SECONDS = int(os.getenv("RESUME_RETRY_BASE_SECONDS", "30"))
RESUME_PROCESSING_TIMEOUT_SECONDS = int(os.getenv("RESUME_PROCESSING_TIMEOUT_SECONDS", "300"))
RESUME_WORKER_POLL_SECONDS = float(os.getenv("RESUME_WORKER_POLL_SECONDS", "1"))
RESUME_SQS_WAIT_SECONDS = int(os.getenv("RESUME_SQS_WAIT_SECONDS", "20"))
RESUME_SQS_VISIBILITY_TIMEOUT_SECONDS = int(
    os.getenv("RESUME_SQS_VISIBILITY_TIMEOUT_SECONDS", "360")
)
AWS_SQS_CONNECT_TIMEOUT_SECONDS = int(os.getenv("AWS_SQS_CONNECT_TIMEOUT_SECONDS", "2"))
AWS_SQS_READ_TIMEOUT_SECONDS = int(os.getenv("AWS_SQS_READ_TIMEOUT_SECONDS", "25"))
AWS_SQS_MAX_ATTEMPTS = int(os.getenv("AWS_SQS_MAX_ATTEMPTS", "2"))
RESUME_SCANNER_BACKEND = os.getenv("RESUME_SCANNER_BACKEND", "development")
RESUME_SCAN_TIMEOUT_SECONDS = int(os.getenv("RESUME_SCAN_TIMEOUT_SECONDS", "30"))
CLAMAV_HOST = os.getenv("CLAMAV_HOST", "127.0.0.1")
CLAMAV_PORT = int(os.getenv("CLAMAV_PORT", "3310"))
RESUME_PROCESS_HARD_TIMEOUT_SECONDS = int(os.getenv("RESUME_PROCESS_HARD_TIMEOUT_SECONDS", "240"))
RESUME_WORKER_CHILD_MEMORY_MB = int(os.getenv('RESUME_WORKER_CHILD_MEMORY_MB', '320'))
RESUME_QUEUE_MAX_OUTSTANDING = int(os.getenv('RESUME_QUEUE_MAX_OUTSTANDING', '200'))
if not 256 <= RESUME_WORKER_CHILD_MEMORY_MB <= 2048:
    raise ImproperlyConfigured('Resume worker memory limit is invalid.')
if not 1 <= RESUME_QUEUE_MAX_OUTSTANDING <= 1000:
    raise ImproperlyConfigured('Resume queue capacity is invalid.')
RESUME_PROCESS_MEMORY_MB = int(os.getenv("RESUME_PROCESS_MEMORY_MB", "768"))
RESUME_WORKER_HEALTH_SECONDS = RESUME_PROCESS_HARD_TIMEOUT_SECONDS + 60
RESUME_QUEUE_ALERT_SECONDS = int(os.getenv("RESUME_QUEUE_ALERT_SECONDS", "600"))
DATA_UPLOAD_MAX_MEMORY_SIZE = 1024 * 1024
FILE_UPLOAD_MAX_MEMORY_SIZE = 1024 * 1024

if not DEBUG:
    if RESUME_QUEUE_BACKEND != "sqs" or not RESUME_SQS_QUEUE_URL:
        raise ImproperlyConfigured(
            "Production resume processing requires RESUME_QUEUE_BACKEND=sqs and "
            "RESUME_SQS_QUEUE_URL."
        )
    if not os.getenv("AWS_SQS_REGION_NAME"):
        raise ImproperlyConfigured("Production SQS requires AWS_SQS_REGION_NAME.")
    if AWS_SQS_READ_TIMEOUT_SECONDS <= RESUME_SQS_WAIT_SECONDS:
        raise ImproperlyConfigured("SQS read timeout must exceed the long-poll wait time.")
    if RESUME_SQS_VISIBILITY_TIMEOUT_SECONDS <= RESUME_PROCESSING_TIMEOUT_SECONDS:
        raise ImproperlyConfigured(
            "SQS visibility timeout must exceed the resume processing timeout."
        )
    if RESUME_SCANNER_BACKEND != "clamav":
        raise ImproperlyConfigured(
            "Production resume processing requires a real malware scanner backend."
        )
    if not 10 <= RESUME_PROCESS_HARD_TIMEOUT_SECONDS < RESUME_PROCESSING_TIMEOUT_SECONDS:
        raise ImproperlyConfigured("Worker hard timeout must be shorter than its lease.")
    if not 256 <= RESUME_PROCESS_MEMORY_MB <= 2048:
        raise ImproperlyConfigured("Worker memory limit must be between 256 and 2048 MB.")

SECURE_SSL_REDIRECT = (
    os.getenv("SECURE_SSL_REDIRECT", "false" if DEBUG else "true").lower() == "true"
)
if not DEBUG and not SECURE_SSL_REDIRECT:
    raise ImproperlyConfigured("Production must enforce HTTPS.")
SESSION_COOKIE_SECURE = not DEBUG
CSRF_COOKIE_SECURE = not DEBUG
SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")
SECURE_HSTS_SECONDS = int(os.getenv("SECURE_HSTS_SECONDS", "0"))
SECURE_CONTENT_TYPE_NOSNIFF = True
X_FRAME_OPTIONS = "DENY"
SECURE_REFERRER_POLICY = "strict-origin-when-cross-origin"

EMAIL_BACKEND = os.getenv("EMAIL_BACKEND", "django.core.mail.backends.locmem.EmailBackend")
DEFAULT_FROM_EMAIL = os.getenv("DEFAULT_FROM_EMAIL", "noreply@enter.example")
EMAIL_HOST = os.getenv("EMAIL_HOST", "")
EMAIL_PORT = int(os.getenv("EMAIL_PORT", "587"))
EMAIL_HOST_USER = os.getenv("EMAIL_HOST_USER", "")
EMAIL_HOST_PASSWORD = os.getenv("EMAIL_HOST_PASSWORD", "")
EMAIL_USE_TLS = os.getenv("EMAIL_USE_TLS", "true").lower() == "true"
EMAIL_USE_SSL = os.getenv("EMAIL_USE_SSL", "false").lower() == "true"
EMAIL_TIMEOUT = int(os.getenv("EMAIL_TIMEOUT", "10"))
if not 1 <= EMAIL_TIMEOUT <= 60:
    raise ImproperlyConfigured("EMAIL_TIMEOUT must be between 1 and 60 seconds.")
ENQUIRY_NOTIFICATION_EMAILS = env_list(
    "ENQUIRY_NOTIFICATION_EMAILS",
    "dikshita@enterrecruitment.com,sheba@enterrecruitment.com",
)
if EMAIL_USE_TLS and EMAIL_USE_SSL:
    raise ImproperlyConfigured("Choose either SMTP STARTTLS or implicit SSL, not both.")
EXPOSE_LOCAL_EMAIL_LINKS = (
    DEBUG and APP_ENV in {"local", "test"}
    and os.getenv("EXPOSE_LOCAL_EMAIL_LINKS", "false").lower() == "true"
)
if not DEBUG and EMAIL_BACKEND in {
    "django.core.mail.backends.locmem.EmailBackend",
    "django.core.mail.backends.console.EmailBackend",
    "django.core.mail.backends.filebased.EmailBackend",
    "django.core.mail.backends.dummy.EmailBackend",
}:
    raise ImproperlyConfigured("Production requires a transactional email backend.")
if not DEBUG and EMAIL_BACKEND == "django.core.mail.backends.smtp.EmailBackend":
    if not (EMAIL_USE_TLS or EMAIL_USE_SSL):
        raise ImproperlyConfigured("Production SMTP requires STARTTLS or implicit SSL.")
    missing_email_variables = [
        name
        for name in ("EMAIL_HOST", "EMAIL_HOST_USER", "EMAIL_HOST_PASSWORD", "DEFAULT_FROM_EMAIL")
        if not os.getenv(name)
    ]
    if missing_email_variables:
        raise ImproperlyConfigured(
            "Production SMTP configuration is missing: " + ", ".join(missing_email_variables)
        )
RESUME_MAX_BYTES = int(os.getenv("RESUME_MAX_BYTES", str(5 * 1024 * 1024)))
RESUME_LOCAL_OCR_ENABLED = os.getenv('RESUME_LOCAL_OCR_ENABLED', 'false').lower() == 'true'
RESUME_LOCAL_OCR_MAX_PAGES = int(os.getenv('RESUME_LOCAL_OCR_MAX_PAGES', '2'))
RESUME_LOCAL_OCR_MAX_FILE_BYTES = int(os.getenv('RESUME_LOCAL_OCR_MAX_FILE_BYTES',
                                                 str(5 * 1024 * 1024)))
RESUME_LOCAL_OCR_TIMEOUT_SECONDS = int(os.getenv('RESUME_LOCAL_OCR_TIMEOUT_SECONDS', '5'))
if (not 1 <= RESUME_LOCAL_OCR_MAX_PAGES <= 3
        or not 1 <= RESUME_LOCAL_OCR_MAX_FILE_BYTES <= RESUME_MAX_BYTES
        or not 1 <= RESUME_LOCAL_OCR_TIMEOUT_SECONDS <= 8):
    raise ImproperlyConfigured('Local resume OCR resource limits are invalid.')
PROFILE_PHOTO_MAX_BYTES = int(os.getenv("PROFILE_PHOTO_MAX_BYTES", str(4 * 1024 * 1024)))
EMAIL_VERIFICATION_TOKEN_TTL_SECONDS = int(
    os.getenv("EMAIL_VERIFICATION_TOKEN_TTL_SECONDS", "86400")
)
PASSWORD_RESET_TOKEN_TTL_SECONDS = int(os.getenv("PASSWORD_RESET_TOKEN_TTL_SECONDS", "3600"))
ACCOUNT_EMAIL_RESEND_COOLDOWN_SECONDS = int(
    os.getenv("ACCOUNT_EMAIL_RESEND_COOLDOWN_SECONDS", "60")
)
if EMAIL_VERIFICATION_TOKEN_TTL_SECONDS <= 0 or PASSWORD_RESET_TOKEN_TTL_SECONDS <= 0:
    raise ImproperlyConfigured("Account token lifetimes must be positive.")
AUTH_TOKEN_TTL_SECONDS = int(os.getenv("AUTH_TOKEN_TTL_SECONDS", "604800"))
SUBMISSION_CONSENT_VERSION = os.getenv(
    "SUBMISSION_CONSENT_VERSION", "candidate-profile-sharing-v1"
)

AI_PROVIDER = os.getenv(
    "AI_PROVIDER",
    "deterministic" if TESTING else "disabled",
).lower()
OPENAI_API_KEY = os.getenv("OPENAI_API_KEY", "")
OPENAI_SEARCH_MODEL = os.getenv("OPENAI_SEARCH_MODEL", "gpt-4o-mini")
OPENAI_API_BASE_URL = os.getenv("OPENAI_API_BASE_URL", "https://api.openai.com/v1")
ANTHROPIC_API_KEY = os.getenv("ANTHROPIC_API_KEY", "")
ANTHROPIC_SEARCH_MODEL = os.getenv("ANTHROPIC_SEARCH_MODEL", "claude-sonnet-5-5")
ANTHROPIC_API_BASE_URL = os.getenv("ANTHROPIC_API_BASE_URL", "https://api.anthropic.com/v1")
ANTHROPIC_API_VERSION = os.getenv("ANTHROPIC_API_VERSION", "2023-06-01")
ANTHROPIC_SEARCH_MAX_OUTPUT_TOKENS = int(
    os.getenv("ANTHROPIC_SEARCH_MAX_OUTPUT_TOKENS", "2048")
)
# Resume interpretation is independent of recruiter search and requires explicit approval.
RESUME_HYBRID_ENABLED = os.getenv("RESUME_HYBRID_ENABLED", "false").lower() == "true"
RESUME_HYBRID_AI_ENABLED = os.getenv("RESUME_HYBRID_AI_ENABLED", "false").lower() == "true"
# Separate scope approval: prior summary-only consent does not authorise field fallback.
RESUME_HYBRID_AI_CONSENT_VERSION = os.getenv("RESUME_HYBRID_AI_CONSENT_VERSION", "")
RESUME_HYBRID_REQUESTS_PER_MINUTE = int(os.getenv("RESUME_HYBRID_REQUESTS_PER_MINUTE", "6"))
RESUME_HYBRID_MAX_CONCURRENT_AI = int(os.getenv("RESUME_HYBRID_MAX_CONCURRENT_AI", "1"))
if not (1 <= RESUME_HYBRID_REQUESTS_PER_MINUTE <= 60
        and 1 <= RESUME_HYBRID_MAX_CONCURRENT_AI <= 4):
    raise ImproperlyConfigured("Invalid hybrid AI concurrency/rate limits.")
RESUME_AI_ENABLED = os.getenv("RESUME_AI_ENABLED", "false").lower() == "true"
# Worker containers set this to true so they crash fast on bad AI config.
# Web/admin services leave it false so incomplete AI config auto-disables AI
# instead of raising ImproperlyConfigured and causing a 502.
RESUME_AI_REQUIRED = os.getenv("RESUME_AI_REQUIRED", "false").lower() == "true"
# Profile sections can use the existing consent, provider and spend controls without
# giving the model authority over employment, skills, education or search.
RESUME_AI_SCOPE = os.getenv("RESUME_AI_SCOPE", "full").lower()
if RESUME_AI_SCOPE not in {"full", "profile_sections"}:
    raise ImproperlyConfigured("RESUME_AI_SCOPE must be full or profile_sections.")
RESUME_AI_EXTERNAL_PROCESSING_APPROVED = (
    os.getenv("RESUME_AI_EXTERNAL_PROCESSING_APPROVED", "false").lower() == "true"
)
RESUME_AI_ALLOW_PAID = os.getenv("RESUME_AI_ALLOW_PAID", "false").lower() == "true"
RESUME_AI_OPENAI_ZDR_APPROVED = (
    os.getenv("RESUME_AI_OPENAI_ZDR_APPROVED", "false").lower() == "true"
)
RESUME_AI_GEMINI_FREE_TIER_APPROVED = (
    os.getenv("RESUME_AI_GEMINI_FREE_TIER_APPROVED", "false").lower() == "true"
)
RESUME_AI_PROVIDER = os.getenv("RESUME_AI_PROVIDER", "anthropic")
RESUME_AI_MODEL = os.getenv("RESUME_AI_MODEL", "")
# Local API processes must not load the resume worker's credential. Production
# keeps its existing mounted-secret configuration; tests never load local dotenv.
_local_resume_worker = (
    os.getenv("ENTER_LOCAL_RESUME_WORKER", "false").lower() == "true"
    or (
        len(sys.argv) > 1
        and sys.argv[1] in {"run_resume_worker", "process_resume_job", "run_engineering_worker"}
    )
)
if APP_ENV == "local" and not TESTING:
    if not _local_resume_worker:
        # Also discard legacy keys inherited from a development auto-reloader.
        os.environ.pop("GEMINI_API_KEY", None)
        os.environ.pop("RESUME_AI_API_KEY", None)
    RESUME_AI_API_KEY = (
        secret_value("RESUME_AI_API_KEY", "RESUME_AI_API_KEY_FILE")
        if _local_resume_worker else ""
    )
    GEMINI_API_KEY = os.getenv("GEMINI_API_KEY", "") if _local_resume_worker else ""
else:
    RESUME_AI_API_KEY = secret_value("RESUME_AI_API_KEY", "RESUME_AI_API_KEY_FILE")
    GEMINI_API_KEY = os.getenv("GEMINI_API_KEY", "")
GEMINI_API_BASE_URL = os.getenv(
    "GEMINI_API_BASE_URL", "https://generativelanguage.googleapis.com/v1beta"
)
RESUME_AI_FALLBACK = os.getenv("RESUME_AI_FALLBACK", "rules")
RESUME_AI_MAX_ATTEMPTS = int(os.getenv("RESUME_AI_MAX_ATTEMPTS", "2"))
RESUME_AI_TIMEOUT_SECONDS = float(os.getenv("RESUME_AI_TIMEOUT_SECONDS", "60"))
RESUME_AI_MAX_INPUT_TOKENS = int(os.getenv("RESUME_AI_MAX_INPUT_TOKENS", "4000"))
RESUME_AI_MAX_INPUT_CHARS = RESUME_AI_MAX_INPUT_TOKENS * 4
RESUME_AI_MAX_OUTPUT_TOKENS = int(os.getenv("RESUME_AI_MAX_OUTPUT_TOKENS", "8000"))
RESUME_AI_DAILY_BUDGET_USD = Decimal(os.getenv("RESUME_AI_DAILY_BUDGET_USD", "0"))
RESUME_AI_MONTHLY_BUDGET_USD = Decimal(os.getenv("RESUME_AI_MONTHLY_BUDGET_USD", "0"))
RESUME_AI_INPUT_USD_PER_MILLION = Decimal(
    os.getenv("RESUME_AI_INPUT_USD_PER_MILLION", "0")
)
RESUME_AI_OUTPUT_USD_PER_MILLION = Decimal(
    os.getenv("RESUME_AI_OUTPUT_USD_PER_MILLION", "0")
)
RESUME_AI_ROLLOUT_MODE = os.getenv("RESUME_AI_ROLLOUT_MODE", "disabled").lower()
try:
    RESUME_AI_CANARY_RESUME_IDS = {
        int(value) for value in env_list("RESUME_AI_CANARY_RESUME_IDS")
    }
except ValueError as error:
    raise ImproperlyConfigured("RESUME_AI_CANARY_RESUME_IDS must contain integers.") from error
if (
    RESUME_AI_FALLBACK not in {"rules", "fail"}
    or RESUME_AI_PROVIDER not in {"anthropic", "openai", "gemini", "local_qwen"}
    or RESUME_AI_ROLLOUT_MODE not in {"disabled", "canary", "consenting"}
    or not 256 <= ANTHROPIC_SEARCH_MAX_OUTPUT_TOKENS <= 20_000
    or not 1 <= RESUME_AI_MAX_ATTEMPTS <= 2
    or not 1 <= RESUME_AI_TIMEOUT_SECONDS <= 60
    or not 256 <= RESUME_AI_MAX_INPUT_TOKENS <= 100_000
    or not 256 <= RESUME_AI_MAX_OUTPUT_TOKENS <= 20_000
    or min(
        RESUME_AI_DAILY_BUDGET_USD,
        RESUME_AI_MONTHLY_BUDGET_USD,
        RESUME_AI_INPUT_USD_PER_MILLION,
        RESUME_AI_OUTPUT_USD_PER_MILLION,
    ) < 0
):
    raise ImproperlyConfigured("Invalid bounded resume AI configuration.")
# Optional conservative INR envelopes, including a buffer for FX and billing taxes.
RESUME_AI_DAILY_BUDGET_INR = Decimal(
    os.getenv("RESUME_AI_DAILY_BUDGET_INR", "50" if RESUME_HYBRID_ENABLED else "0")
)
RESUME_AI_MONTHLY_BUDGET_INR = Decimal(
    os.getenv("RESUME_AI_MONTHLY_BUDGET_INR", "1000" if RESUME_HYBRID_ENABLED else "0")
)
RESUME_AI_INR_PER_USD_CEILING = Decimal(os.getenv("RESUME_AI_INR_PER_USD_CEILING", "150"))
if RESUME_AI_DAILY_BUDGET_INR or RESUME_AI_MONTHLY_BUDGET_INR:
    if (not RESUME_AI_DAILY_BUDGET_INR.is_finite()
        or not RESUME_AI_MONTHLY_BUDGET_INR.is_finite()
        or not RESUME_AI_INR_PER_USD_CEILING.is_finite()
        or RESUME_AI_DAILY_BUDGET_INR <= 0 or RESUME_AI_MONTHLY_BUDGET_INR <= 0
        or RESUME_AI_INR_PER_USD_CEILING <= 0):
        raise ImproperlyConfigured("INR AI budgets and conversion ceiling must be positive.")
    RESUME_AI_DAILY_BUDGET_USD = min(
        RESUME_AI_DAILY_BUDGET_USD or Decimal("Infinity"),
        RESUME_AI_DAILY_BUDGET_INR / RESUME_AI_INR_PER_USD_CEILING,
    )
    RESUME_AI_MONTHLY_BUDGET_USD = min(
        RESUME_AI_MONTHLY_BUDGET_USD or Decimal("Infinity"),
        RESUME_AI_MONTHLY_BUDGET_INR / RESUME_AI_INR_PER_USD_CEILING,
    )

RESUME_AI_BUDGET_ENFORCED = RESUME_AI_ALLOW_PAID or (
    RESUME_AI_PROVIDER == "gemini" and RESUME_AI_GEMINI_FREE_TIER_APPROVED
)
if APP_ENV == "production" and RESUME_AI_GEMINI_FREE_TIER_APPROVED:
    raise ImproperlyConfigured(
        "Production candidate resumes must never use Gemini unpaid services."
    )
if (
    APP_ENV == "production"
    and RESUME_AI_ENABLED
    and RESUME_AI_PROVIDER == "gemini"
    and not RESUME_AI_ALLOW_PAID
):
    raise ImproperlyConfigured(
        "Production Gemini resume AI requires an approved paid service account."
    )
if RESUME_AI_ENABLED and RESUME_AI_BUDGET_ENFORCED and (
    not RESUME_AI_DAILY_BUDGET_USD
    or not RESUME_AI_MONTHLY_BUDGET_USD
    or not (RESUME_AI_INPUT_USD_PER_MILLION or RESUME_AI_OUTPUT_USD_PER_MILLION)
):
    _resume_ai_config_error(
        "Resume AI requires daily/monthly budgets and configured token prices."
    )
if RESUME_AI_ENABLED and not RESUME_AI_MODEL:
    _resume_ai_config_error("RESUME_AI_MODEL must be an explicitly verified model ID.")
if RESUME_AI_ENABLED and (
    RESUME_AI_MAX_ATTEMPTS * RESUME_AI_TIMEOUT_SECONDS + RESUME_SCAN_TIMEOUT_SECONDS + 30
    >= RESUME_PROCESSING_TIMEOUT_SECONDS
):
    _resume_ai_config_error("Resume worker lease must exceed the bounded AI/scan budget.")
AI_REQUEST_TIMEOUT_SECONDS = float(
    os.getenv("AI_REQUEST_TIMEOUT_SECONDS", os.getenv("SEARCH_AI_TIMEOUT_SECONDS", "12"))
)
AI_ALLOW_DETERMINISTIC_FALLBACK = (
    os.getenv(
        "AI_ALLOW_DETERMINISTIC_FALLBACK",
        os.getenv("SEARCH_AI_ALLOW_FALLBACK", "false"),
    ).lower()
    == "true"
)

if not DEBUG:
    if AI_PROVIDER not in {"anthropic", "disabled", "openai"}:
        raise ImproperlyConfigured("Production AI_PROVIDER must be disabled, anthropic or openai.")
    provider_key = OPENAI_API_KEY if AI_PROVIDER == "openai" else ANTHROPIC_API_KEY
    if AI_PROVIDER != "disabled" and not provider_key:
        raise ImproperlyConfigured(
            f"Production AI_PROVIDER={AI_PROVIDER} requires its server-side API key."
        )

    if AI_ALLOW_DETERMINISTIC_FALLBACK:
        raise ImproperlyConfigured(
            "Production AI search must fail clearly instead of silently using "
            "deterministic fallback."
        )

# Disabled by default: existing staging behavior is unchanged.
CANDIDATE_ONLY = APP_ENV == "production" and os.getenv("CANDIDATE_ONLY", "false").lower() == "true"
CANDIDATE_REGISTRATION_PAUSED = (
    os.getenv("CANDIDATE_REGISTRATION_PAUSED", "false").lower() == "true"
)
RESUME_UPLOADS_PAUSED = os.getenv("RESUME_UPLOADS_PAUSED", "false").lower() == "true"

# India-first registration is self-declared and enforced server-side. It reduces
# unsupported registrations but is not represented as proof of physical location.
_registration_countries = os.getenv(
    "CANDIDATE_REGISTRATION_COUNTRIES", "IN" if APP_ENV == "production" else ""
)
CANDIDATE_REGISTRATION_COUNTRIES = {
    code.strip().upper() for code in _registration_countries.split(",") if code.strip()
}
if any(len(code) != 2 or not code.isalpha() for code in CANDIDATE_REGISTRATION_COUNTRIES):
    raise ImproperlyConfigured("CANDIDATE_REGISTRATION_COUNTRIES must contain ISO alpha-2 codes.")

# Supply the approved Karnataka calendar as comma-separated YYYY-MM-DD values.
# Empty is permitted while automation is disabled; production enforcement fails closed.
_business_holidays = os.getenv("LEGAL_BUSINESS_HOLIDAYS", "")
try:
    LEGAL_BUSINESS_HOLIDAYS = {
        date.fromisoformat(value.strip())
        for value in _business_holidays.split(",")
        if value.strip()
    }
except ValueError as error:
    raise ImproperlyConfigured("LEGAL_BUSINESS_HOLIDAYS must contain ISO dates.") from error
RETENTION_REMINDER_DELIVERY_ENABLED = (
    os.getenv("RETENTION_REMINDER_DELIVERY_ENABLED", "false").lower() == "true"
)
RETENTION_DELETION_ENABLED = (
    os.getenv("RETENTION_DELETION_ENABLED", "false").lower() == "true"
)
ANCILLARY_RETENTION_ENABLED = (
    os.getenv("ANCILLARY_RETENTION_ENABLED", "false").lower() == "true"
)
RETENTION_REMINDER_MAX_ATTEMPTS = int(os.getenv("RETENTION_REMINDER_MAX_ATTEMPTS", "5"))

# This is a release gate, not legal text. Approval must refer to the actual published documents.
LEGAL_CONTENT_APPROVED = os.getenv("LEGAL_CONTENT_APPROVED", "false").lower() == "true"
LEGAL_WORKFLOW_PREVIEW = os.getenv("LEGAL_WORKFLOW_PREVIEW", "false").lower() == "true"
LEGAL_WORKFLOW_ENABLED = LEGAL_WORKFLOW_PREVIEW or LEGAL_CONTENT_APPROVED
LEGAL_DOCUMENT_ROOT = Path(
    os.getenv("LEGAL_DOCUMENT_ROOT", str(BASE_DIR.parent / "deploy"))
)
LEGAL_PRIVACY_VERSION = os.getenv(
    "LEGAL_PRIVACY_VERSION", "enter-candidate-privacy-v1.0"
)
LEGAL_TERMS_VERSION = os.getenv("LEGAL_TERMS_VERSION", "enter-candidate-terms-v1.0")
LEGAL_AGE_VERSION = os.getenv("LEGAL_AGE_VERSION", "enter-candidate-age-v1.0")
LEGAL_SUBMISSION_VERSION = os.getenv(
    "LEGAL_SUBMISSION_VERSION", "enter-candidate-submission-v1.0"
)
LEGAL_RESUME_AI_APPROVED = (
    os.getenv("LEGAL_RESUME_AI_APPROVED", "false").lower() == "true"
)
LEGAL_RESUME_AI_VERSION = os.getenv(
    "LEGAL_RESUME_AI_VERSION", "enter-resume-ai-consent-v1.0"
)
LEGAL_EFFECTIVE_DATE = os.getenv("LEGAL_EFFECTIVE_DATE", "")
LEGAL_PRIVACY_EFFECTIVE_DATE = os.getenv("LEGAL_PRIVACY_EFFECTIVE_DATE", "")
LEGAL_RESUME_SERVICE_EFFECTIVE_DATE = os.getenv("LEGAL_RESUME_SERVICE_EFFECTIVE_DATE", "")
LEGAL_PRIVACY_SHA256 = os.getenv("LEGAL_PRIVACY_SHA256", "")
LEGAL_TERMS_SHA256 = os.getenv("LEGAL_TERMS_SHA256", "")
LEGAL_AGE_SHA256 = os.getenv("LEGAL_AGE_SHA256", "")
LEGAL_SUBMISSION_SHA256 = os.getenv("LEGAL_SUBMISSION_SHA256", "")
LEGAL_RESUME_AI_SHA256 = os.getenv("LEGAL_RESUME_AI_SHA256", "")
# Option 1 is a separately classified service request, never inferred AI consent.
LEGAL_RESUME_SERVICE_APPROVED = (
    os.getenv("LEGAL_RESUME_SERVICE_APPROVED", "false").lower() == "true"
)
LEGAL_RESUME_SERVICE_VERSION = os.getenv("LEGAL_RESUME_SERVICE_VERSION", "")
LEGAL_RESUME_SERVICE_SHA256 = os.getenv("LEGAL_RESUME_SERVICE_SHA256", "")
LEGAL_RESUME_SERVICE_PRIVACY_SHA256 = os.getenv("LEGAL_RESUME_SERVICE_PRIVACY_SHA256", "")
LEGAL_RESUME_SERVICE_DECISION_REFERENCE = os.getenv("LEGAL_RESUME_SERVICE_DECISION_REFERENCE", "")
RESUME_SERVICE_STARTS_AT = os.getenv("RESUME_SERVICE_STARTS_AT", "")
# One reviewed manifest pins every published legal version and content hash.
# Environment values may repeat a pin for operational compatibility, but cannot
# override it. A document or version change therefore requires a manifest change.
LEGAL_RELEASE_MANIFEST_PATH = BASE_DIR.parent / "deploy/LEGAL_RELEASE.json"
try:
    _legal_release = json.loads(LEGAL_RELEASE_MANIFEST_PATH.read_text(encoding="utf-8"))
    if _legal_release.get("schema") != 1:
        raise ValueError("unsupported legal release manifest")
    _legal_pins = _legal_release["documents"]
    for _purpose in ("terms", "privacy", "age", "submission", "resume_processing"):
        _entry = _legal_pins[_purpose]
        for _suffix, _value in (("VERSION", _entry["version"]), ("SHA256", _entry["sha256"])):
            _setting_purpose = (
                "RESUME_SERVICE" if _purpose == "resume_processing" else _purpose.upper()
            )
            _name = f"LEGAL_{_setting_purpose}_{_suffix}"
            if not isinstance(_value, str) or not _value or (
                _suffix == "SHA256" and (len(_value) != 64 or
                                        any(c not in "0123456789abcdef" for c in _value))
            ):
                raise ValueError("invalid legal release pin")
            if os.getenv(_name) and os.environ[_name] != _value:
                raise ValueError("legal environment differs from reviewed manifest")
            globals()[_name] = _value
except (OSError, ValueError, KeyError, TypeError) as _legal_error:
    raise ImproperlyConfigured("Published legal release manifest is invalid.") from _legal_error
_service_permission_configured = (
    LEGAL_RESUME_SERVICE_APPROVED and LEGAL_CONTENT_APPROVED and not LEGAL_WORKFLOW_PREVIEW
    and LEGAL_RESUME_SERVICE_VERSION and len(LEGAL_RESUME_SERVICE_SHA256) == 64
    and LEGAL_RESUME_SERVICE_DECISION_REFERENCE and RESUME_SERVICE_STARTS_AT
    and LEGAL_RESUME_SERVICE_PRIVACY_SHA256 == LEGAL_PRIVACY_SHA256
    and len(LEGAL_RESUME_SERVICE_PRIVACY_SHA256) == 64
    and LEGAL_RESUME_SERVICE_EFFECTIVE_DATE and LEGAL_PRIVACY_EFFECTIVE_DATE
)
if RESUME_AI_ENABLED and not _service_permission_configured and (
    not LEGAL_RESUME_AI_APPROVED
    or not LEGAL_RESUME_AI_VERSION
    or not LEGAL_RESUME_AI_SHA256
):
    _resume_ai_config_error(
        "Resume AI requires approved hash-pinned consent or requested-service authorisation."
    )
if LEGAL_WORKFLOW_PREVIEW and (not DEBUG or APP_ENV not in {"local", "test"}):
    raise ImproperlyConfigured("Unpublished legal workflow requires local development/test.")
if LEGAL_WORKFLOW_PREVIEW:
    # Unpublished review must not send messages to real recipients.
    EMAIL_BACKEND = "django.core.mail.backends.locmem.EmailBackend"
if APP_ENV == "production" and LEGAL_CONTENT_APPROVED:
    required_legal_release_values = {
        "LEGAL_EFFECTIVE_DATE": LEGAL_EFFECTIVE_DATE,
        "LEGAL_PRIVACY_SHA256": LEGAL_PRIVACY_SHA256,
        "LEGAL_TERMS_SHA256": LEGAL_TERMS_SHA256,
        "LEGAL_AGE_SHA256": LEGAL_AGE_SHA256,
        "LEGAL_SUBMISSION_SHA256": LEGAL_SUBMISSION_SHA256,
    }
    missing_legal_release_values = [
        name for name, value in required_legal_release_values.items() if not value
    ]
    if missing_legal_release_values:
        raise ImproperlyConfigured(
            "Published legal release is missing immutable evidence: "
            + ", ".join(missing_legal_release_values)
        )
    if CANDIDATE_REGISTRATION_COUNTRIES != {"IN"}:
        raise ImproperlyConfigured(
            "The approved candidate launch requires CANDIDATE_REGISTRATION_COUNTRIES=IN."
        )
if APP_ENV == "production" and (
    RETENTION_REMINDER_DELIVERY_ENABLED
    or RETENTION_DELETION_ENABLED
    or ANCILLARY_RETENTION_ENABLED
):
    if not LEGAL_CONTENT_APPROVED:
        raise ImproperlyConfigured("Retention automation requires approved legal content.")
    if not LEGAL_BUSINESS_HOLIDAYS:
        raise ImproperlyConfigured(
            "Retention automation requires the approved LEGAL_BUSINESS_HOLIDAYS calendar."
        )

REST_FRAMEWORK = {
    "DEFAULT_AUTHENTICATION_CLASSES": ["talent.authentication.ExpiringTokenAuthentication"],
    "DEFAULT_PERMISSION_CLASSES": ["rest_framework.permissions.IsAuthenticated"],
    "DEFAULT_RENDERER_CLASSES": ["rest_framework.renderers.JSONRenderer"],
    "EXCEPTION_HANDLER": "talent.exceptions.api_exception_handler",
    "DEFAULT_THROTTLE_RATES": {
        "login": os.getenv("LOGIN_RATE_LIMIT", "1000/hour" if DEBUG else "10/min"),
        "signup": os.getenv("SIGNUP_RATE_LIMIT", "1000/hour" if DEBUG else "5/hour"),
        "verification": os.getenv(
            "VERIFICATION_RATE_LIMIT", "1000/hour" if DEBUG else "5/hour"
        ),
        "verification_consume": os.getenv(
            "VERIFICATION_CONSUME_RATE_LIMIT", "1000/hour" if DEBUG else "60/hour"
        ),
        "password_reset": os.getenv(
            "PASSWORD_RESET_RATE_LIMIT", "1000/hour" if DEBUG else "5/hour"
        ),
        "password_reset_confirm": os.getenv(
            "PASSWORD_RESET_CONFIRM_RATE_LIMIT", "1000/hour" if DEBUG else "30/hour"
        ),
        "resume_upload": os.getenv(
            "RESUME_UPLOAD_RATE_LIMIT", "1000/hour" if DEBUG else "10/hour"
        ),
        "employee_transition": os.getenv(
            "EMPLOYEE_TRANSITION_RATE_LIMIT", "1000/hour" if DEBUG else "5/hour"
        ),
        "hiring_enquiry": os.getenv(
            "HIRING_ENQUIRY_RATE_LIMIT", "1000/hour" if DEBUG else "5/hour"
        ),
        "recruiter_search": os.getenv(
            "RECRUITER_SEARCH_RATE_LIMIT", "1000/hour" if DEBUG else "120/hour"
        ),
    },
}

LOGGING = {
    "version": 1,
    "disable_existing_loggers": False,
    "formatters": {
        "standard": {
            "format": "{asctime} {levelname} {name} {message}",
            "style": "{",
        }
    },
    "filters": {
        "redact_sensitive": {"()": "talent.logging_filters.SensitiveValueFilter"},
    },
    "handlers": {
        "console": {
            "class": "logging.StreamHandler",
            "formatter": "standard",
            "filters": ["redact_sensitive"],
        }
    },
    "root": {"handlers": ["console"], "level": os.getenv("LOG_LEVEL", "INFO")},
    "loggers": {
        "django.server": {"handlers": ["console"], "propagate": False, "level": "WARNING"}
    },
}

if not DEBUG:
    SECURE_HSTS_SECONDS = int(os.getenv("SECURE_HSTS_SECONDS", "31536000"))
    SECURE_HSTS_INCLUDE_SUBDOMAINS = True
    SECURE_HSTS_PRELOAD = True
    SESSION_COOKIE_HTTPONLY = True
    SESSION_COOKIE_SAMESITE = "Lax"
    CSRF_COOKIE_SAMESITE = AUTH_COOKIE_SAMESITE
    CSRF_COOKIE_HTTPONLY = True

# Candidate OAuth is opt-in. Credentials are backend-only and never VITE variables.
# Existing-account linking is opt-in outside local/test; never changes profile fields.
GOOGLE_DIRECT_CANDIDATE_LOGIN_ENABLED = os.getenv(
    "GOOGLE_DIRECT_CANDIDATE_LOGIN_ENABLED", "false"
).lower() == "true"
GOOGLE_OAUTH_ENABLED = os.getenv("GOOGLE_OAUTH_ENABLED", "false").lower() == "true"
GOOGLE_OAUTH_CLIENT_ID = os.getenv("GOOGLE_OAUTH_CLIENT_ID", "")
GOOGLE_OAUTH_CLIENT_SECRET = os.getenv("GOOGLE_OAUTH_CLIENT_SECRET", "")
GOOGLE_OAUTH_REDIRECT_URI = os.getenv("GOOGLE_OAUTH_REDIRECT_URI", "")
GOOGLE_OAUTH_TRANSACTION_TTL_SECONDS = 600
if GOOGLE_OAUTH_ENABLED:
    if not all([GOOGLE_OAUTH_CLIENT_ID, GOOGLE_OAUTH_CLIENT_SECRET, GOOGLE_OAUTH_REDIRECT_URI]):
        raise ImproperlyConfigured(
            "Google OAuth requires client ID, secret and exact callback URI."
        )
    callback = urlsplit(GOOGLE_OAUTH_REDIRECT_URI)
    frontend = urlsplit(FRONTEND_URL)
    if (callback.username or callback.password or callback.query or callback.fragment
            or callback.path != "/api/v1/auth/google/callback/"):
        raise ImproperlyConfigured("Google OAuth callback must be the exact backend callback URL.")
    local_callback = DEBUG and APP_ENV in {"local", "test"} and callback.hostname in {
        "localhost", "127.0.0.1",
    }
    if not local_callback and (
        callback.scheme != "https" or callback.netloc != frontend.netloc
    ):
        raise ImproperlyConfigured("Google OAuth requires the same public HTTPS origin.")
    if callback.scheme not in {"http", "https"} or not callback.netloc:
        raise ImproperlyConfigured("Google OAuth callback is invalid.")

# Separate default-off release gate: approval evidence and published document hashes
# are required; enabling OAuth alone never enables the revised signup mechanism.
GOOGLE_SIGNUP_AUTOCREATE_ENABLED = (
    os.getenv("GOOGLE_SIGNUP_AUTOCREATE_ENABLED", "false").lower() == "true"
)
# Explicit approved no-notice release; never infer Terms, age or country consent.
GOOGLE_SIGNUP_NO_NOTICE_ENABLED = (
    os.getenv("GOOGLE_SIGNUP_NO_NOTICE_ENABLED", "false").lower() == "true"
)
GOOGLE_SIGNUP_APPROVAL_FILE = os.getenv("GOOGLE_SIGNUP_APPROVAL_FILE", "")
GOOGLE_SIGNUP_APPROVAL_SHA256 = os.getenv("GOOGLE_SIGNUP_APPROVAL_SHA256", "")

# The terms-only signup revision is authorized for isolated local testing only.
CANDIDATE_SIMPLE_SIGNUP_ENABLED = (
    os.getenv("CANDIDATE_SIMPLE_SIGNUP_ENABLED", "false").lower() == "true"
)
if CANDIDATE_SIMPLE_SIGNUP_ENABLED and (not DEBUG or APP_ENV not in {"local", "test"}):
    raise ImproperlyConfigured("Terms-only signup is currently authorized for local testing only.")
if CANDIDATE_SIMPLE_SIGNUP_ENABLED and CANDIDATE_REGISTRATION_COUNTRIES:
    raise ImproperlyConfigured("Terms-only signup must not infer a registration country.")

RESUME_LAYOUT_MODE = os.getenv('RESUME_LAYOUT_MODE', 'disabled').lower()
if RESUME_LAYOUT_MODE not in {'disabled', 'shadow', 'enabled'}:
    raise ImproperlyConfigured('RESUME_LAYOUT_MODE must be disabled, shadow, or enabled.')

# Local evidence extraction never sends resume data to an external provider.
# Production/staging must opt in explicitly after validation.
ENGINEERING_EXTRACTION_ENABLED = os.getenv(
    "ENGINEERING_EXTRACTION_ENABLED", "true" if APP_ENV == "local" else "false"
).lower() == "true"

# Engineering AI shares the resume provider, per-resume consent and budget ledger.
ENGINEERING_AI_ENABLED = os.getenv("ENGINEERING_AI_ENABLED", "false").lower() == "true"

# Local semantic search sends no evidence to external services.
ENGINEERING_SEMANTIC_ENABLED = os.getenv(
    'ENGINEERING_SEMANTIC_ENABLED', 'true' if APP_ENV == 'local' else 'false'
).lower() == 'true'
ENGINEERING_EMBEDDING_PATH = Path(os.getenv(
    'ENGINEERING_EMBEDDING_PATH', str(BASE_DIR / 'semantic_models' / 'potion-base-8M')))
ENGINEERING_SEMANTIC_MIN_SIMILARITY = float(os.getenv('ENGINEERING_SEMANTIC_MIN_SIMILARITY','0.32'))
ENGINEERING_SEMANTIC_MAX_ASSERTIONS = 5000

# Zero preserves the existing shared resume allowance. A positive explicit value
# permits bounded multi-project engineering requests without relaxing spend/consent gates.
ENGINEERING_AI_MAX_REQUESTS_PER_RESUME = int(
    os.getenv("ENGINEERING_AI_MAX_REQUESTS_PER_RESUME", "0")
)
if not 0 <= ENGINEERING_AI_MAX_REQUESTS_PER_RESUME <= 12:
    raise ImproperlyConfigured("Engineering request allowance must be between 0 and 12.")

# Offline local-model evaluation is opt-in. This gate does not grant candidate consent.
LOCAL_QWEN_PYTHON = os.getenv("LOCAL_QWEN_PYTHON", "")
LOCAL_QWEN_MODEL_PATH = os.getenv("LOCAL_QWEN_MODEL_PATH", "")
LOCAL_QWEN_CANDIDATE_APPROVED = os.getenv("LOCAL_QWEN_CANDIDATE_APPROVED", "false") == "true"
LOCAL_QWEN_TIMEOUT_SECONDS = int(os.getenv("LOCAL_QWEN_TIMEOUT_SECONDS", "180"))
if not 1 <= LOCAL_QWEN_TIMEOUT_SECONDS <= 300:
    raise ImproperlyConfigured("Local Qwen timeout must be between 1 and 300 seconds.")

if RESUME_AI_ENABLED and RESUME_AI_SCOPE == "profile_sections" and (
    AI_PROVIDER != "disabled" or ENGINEERING_AI_ENABLED
):
    _resume_ai_config_error(
        "Profile-section AI requires recruiter search and engineering AI disabled."
    )


# Candidate-only release: notification delivery is explicitly activated at final GO.
CANDIDATE_JOB_EMAIL_ENABLED = os.getenv("CANDIDATE_JOB_EMAIL_ENABLED", "false").lower() == "true"
# The release never enables local-only review or recruiter authentication pilots.
RESUME_REVIEW_AI_ENABLED = False
LOCAL_DUAL_ROLE_EMAILS = set()

if RESUME_HYBRID_AI_ENABLED and (not RESUME_HYBRID_ENABLED or RESUME_AI_PROVIDER != "gemini"):
    raise ImproperlyConfigured("Hybrid AI requires the shared engine and Gemini provider.")

# Optional read-only service account, mounted privately; never put credentials in the UI/database.
CANDIDATE_IMPORT_GOOGLE_CREDENTIALS = os.getenv("CANDIDATE_IMPORT_GOOGLE_CREDENTIALS", "")
