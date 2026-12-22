import os
from pathlib import Path
from dotenv import load_dotenv
from django.core.exceptions import ImproperlyConfigured

BASE_DIR = Path(__file__).resolve().parent.parent
load_dotenv(BASE_DIR / '.env')
SECRET_KEY = os.getenv('DJANGO_SECRET_KEY', 'dev-only-change-me')
DEBUG = os.getenv('DEBUG', 'True').lower() == 'true'
LANGUAGE_CODE = 'en-in'
PLANNER_BROWSER_LIMIT = int(os.getenv('PLANNER_BROWSER_LIMIT', '6'))
PLANNER_SERVICE_LIMIT = int(os.getenv('PLANNER_SERVICE_LIMIT', '20'))
if not 1 <= PLANNER_BROWSER_LIMIT <= PLANNER_SERVICE_LIMIT:
    raise ImproperlyConfigured('Planning limits must satisfy 1 <= browser <= service.')
TIME_ZONE = 'Asia/Kolkata'
USE_I18N = True
USE_TZ = True
ALLOWED_HOSTS = ["localhost", "127.0.0.1", "[::1]"]
if os.getenv("RENDER_EXTERNAL_HOSTNAME"):
    ALLOWED_HOSTS.append(os.environ["RENDER_EXTERNAL_HOSTNAME"])
if not DEBUG:
    SECRET_KEY = os.environ["DJANGO_SECRET_KEY"]
    SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")
    SESSION_COOKIE_SECURE = CSRF_COOKIE_SECURE = True
    SECURE_CONTENT_TYPE_NOSNIFF = True
    SECURE_SSL_REDIRECT = True
    SECURE_REDIRECT_EXEMPT = [r'^health/$']
    SECURE_HSTS_SECONDS = 3600
    X_FRAME_OPTIONS = 'DENY'

ROOT_URLCONF = 'travel_planner.urls'
MIDDLEWARE = [
    'django.middleware.security.SecurityMiddleware',
    'django.middleware.clickjacking.XFrameOptionsMiddleware',
    'whitenoise.middleware.WhiteNoiseMiddleware',
    'django.contrib.sessions.middleware.SessionMiddleware',
    'django.middleware.common.CommonMiddleware',
    'django.middleware.csrf.CsrfViewMiddleware',
]
INSTALLED_APPS = ['django.contrib.contenttypes', 'django.contrib.sessions', 'django.contrib.staticfiles', 'planner']
TEMPLATES = [{'BACKEND': 'django.template.backends.django.DjangoTemplates', 'DIRS': [BASE_DIR / 'templates'], 'APP_DIRS': True, 'OPTIONS': {'context_processors': []}}]
WSGI_APPLICATION = 'travel_planner.wsgi.application'
DATABASES = {'default': {'ENGINE': 'django.db.backends.sqlite3', 'NAME': os.getenv('SQLITE_PATH') or BASE_DIR / 'db.sqlite3', 'OPTIONS': {'timeout': 30}}}
STATIC_ROOT = BASE_DIR / 'staticfiles'
STATIC_URL = '/static/'
STATICFILES_DIRS = [BASE_DIR / 'static']
DEFAULT_AUTO_FIELD = 'django.db.models.BigAutoField'

LOGGING = {
    "version": 1,
    "disable_existing_loggers": False,
    "handlers": {"planner_console": {"class": "logging.StreamHandler"}},
    "loggers": {
        "planner.views": {"handlers": ["planner_console"], "level": "INFO", "propagate": False},
    },
}
