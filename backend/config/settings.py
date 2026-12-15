"""
Django settings for IT HubPro — учёт проектов и финансов IT-компании.
"""

import os
from datetime import timedelta
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent

# --- Управление через переменные окружения (в dev остаются те же дефолты) ---
SECRET_KEY = os.environ.get(
    'DJANGO_SECRET_KEY',
    'django-insecure-m-%!udn)qv3^-p-jjotyy*vw&parhcpl218#2tek*=x%qubt$2',
)

DEBUG = os.environ.get('DJANGO_DEBUG', 'True') == 'True'

ALLOWED_HOSTS = os.environ.get('DJANGO_ALLOWED_HOSTS', '*').split(',')

CSRF_TRUSTED_ORIGINS = [
    o for o in os.environ.get('DJANGO_CSRF_TRUSTED_ORIGINS', '').split(',') if o
]


INSTALLED_APPS = [
    'django.contrib.admin',
    'django.contrib.auth',
    'django.contrib.contenttypes',
    'django.contrib.sessions',
    'django.contrib.messages',
    'django.contrib.staticfiles',
    # 3rd party
    'rest_framework',
    'drf_spectacular',
    'corsheaders',
    # local
    'core',
]

MIDDLEWARE = [
    'django.middleware.security.SecurityMiddleware',
    'corsheaders.middleware.CorsMiddleware',
    'django.contrib.sessions.middleware.SessionMiddleware',
    'django.middleware.common.CommonMiddleware',
    'django.middleware.csrf.CsrfViewMiddleware',
    'django.contrib.auth.middleware.AuthenticationMiddleware',
    'django.contrib.messages.middleware.MessageMiddleware',
    'django.middleware.clickjacking.XFrameOptionsMiddleware',
]

ROOT_URLCONF = 'config.urls'

TEMPLATES = [
    {
        'BACKEND': 'django.template.backends.django.DjangoTemplates',
        'DIRS': [],
        'APP_DIRS': True,
        'OPTIONS': {
            'context_processors': [
                'django.template.context_processors.request',
                'django.contrib.auth.context_processors.auth',
                'django.contrib.messages.context_processors.messages',
            ],
        },
    },
]

WSGI_APPLICATION = 'config.wsgi.application'


DATABASES = {
    'default': {
        'ENGINE': 'django.db.backends.sqlite3',
        'NAME': BASE_DIR / 'db.sqlite3',
    }
}


AUTH_USER_MODEL = 'core.User'

AUTH_PASSWORD_VALIDATORS = [
    {'NAME': 'django.contrib.auth.password_validation.MinimumLengthValidator'},
]


LANGUAGE_CODE = 'ru'
TIME_ZONE = 'Asia/Almaty'
USE_I18N = True
USE_TZ = True

STATIC_URL = 'static/'
STATIC_ROOT = BASE_DIR / 'staticfiles'  # сюда collectstatic собирает статику Django-админки

DEFAULT_AUTO_FIELD = 'django.db.models.BigAutoField'

# --- Продакшн: за nginx c TLS ---
if not DEBUG:
    SECURE_PROXY_SSL_HEADER = ('HTTP_X_FORWARDED_PROTO', 'https')
    SESSION_COOKIE_SECURE = True
    CSRF_COOKIE_SECURE = True


REST_FRAMEWORK = {
    'DEFAULT_AUTHENTICATION_CLASSES': (
        # API-ключ (ИИ, интеграции) проверяется первым; токены сотрудников — следующим
        'core.authentication.ApiKeyAuthentication',
        'rest_framework_simplejwt.authentication.JWTAuthentication',
    ),
    'DEFAULT_SCHEMA_CLASS': 'drf_spectacular.openapi.AutoSchema',
    'DEFAULT_PERMISSION_CLASSES': (
        'rest_framework.permissions.IsAuthenticated',
    ),
    'DEFAULT_RENDERER_CLASSES': (
        'rest_framework.renderers.JSONRenderer',
    ),
    'EXCEPTION_HANDLER': 'core.exceptions.exception_handler',
    # лимит задач с публичного сайта с одного IP
    'DEFAULT_THROTTLE_RATES': {'public_tasks': '20/hour'},
    # на проде запросы идут через nginx: реальный IP клиента — последний в X-Forwarded-For
    'NUM_PROXIES': 1,
}

# Вход сохраняется надолго: пропуск (access) живёт сутки и сам продлевается по refresh-токену.
# Refresh — 90 дней и обновляется при каждом продлении: кто заходит хотя бы раз в 3 месяца,
# пароль больше не вводит. Старые refresh не отзываем — иначе две вкладки «выбивали» бы друг друга.
SIMPLE_JWT = {
    'ACCESS_TOKEN_LIFETIME': timedelta(days=1),
    'REFRESH_TOKEN_LIFETIME': timedelta(days=90),
    'ROTATE_REFRESH_TOKENS': True,
    'BLACKLIST_AFTER_ROTATION': False,
    'UPDATE_LAST_LOGIN': True,
}

CORS_ALLOW_ALL_ORIGINS = True
CORS_ALLOW_CREDENTIALS = True

# Валюта интерфейса — тенге
CURRENCY_CODE = 'KZT'
CURRENCY_SYMBOL = '₸'

# --- Описание API (OpenAPI) — для ИИ-ассистентов и интеграций: /api/schema/, /api/docs/ ---
SPECTACULAR_SETTINGS = {
    'TITLE': 'IT HubPro API',
    'DESCRIPTION': (
        'API системы IT HubPro: задачи и подзадачи сотрудников, клиенты (CRM), проекты, оплаты, '
        'пользователи, планы, расходы.\n\n'
        '**Авторизация:** заголовок `Authorization: Bearer <API-ключ>` (ключ начинается с `ihp_`). '
        'Ключ создаётся в разделе «Настройки → API-ключи для ИИ» и действует от имени создавшего его админа.\n\n'
        'Даты — `ГГГГ-ММ-ДД`, суммы — в тенге. Ошибки приходят в поле `detail` на русском.'
    ),
    'VERSION': '1.0.0',
    'SERVE_INCLUDE_SCHEMA': False,
    'SERVE_PERMISSIONS': ['rest_framework.permissions.AllowAny'],
    'SERVERS': [{'url': os.environ.get('API_PUBLIC_URL', 'https://ithubpro.inbrain.kz'), 'description': 'IT HubPro'}],
    'COMPONENT_SPLIT_REQUEST': True,
    'PREPROCESSING_HOOKS': ['core.schema.drop_put'],
    'SCHEMA_PATH_PREFIX': r'/api/',
}

# --- Push-уведомления на телефон (Web Push). Ключи генерирует server-deploy.sh в .env ---
VAPID_PUBLIC_KEY = os.environ.get('VAPID_PUBLIC_KEY', '')
VAPID_PRIVATE_KEY = os.environ.get('VAPID_PRIVATE_KEY', '')
VAPID_SUBJECT = os.environ.get('VAPID_SUBJECT', 'mailto:admin@inbrain.kz')
PUSH_SYNC = False
