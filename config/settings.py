import os
from django.core.exceptions import ImproperlyConfigured
from .environment import *
from .network import local_lan_ipv4

SECRET_KEY = os.environ.get('SECRET_KEY', '')
if len(SECRET_KEY) < 50 or SECRET_KEY.startswith('REPLACE_'):
    raise ImproperlyConfigured('Set a random SECRET_KEY (50+ characters) in the private .env')
DEBUG = False
ALLOWED_HOSTS = [x.strip() for x in os.environ.get('ALLOWED_HOSTS', '127.0.0.1,localhost').split(',') if x.strip()]
if not ALLOWED_HOSTS or '*' in ALLOWED_HOSTS:
    raise ImproperlyConfigured('ALLOWED_HOSTS must contain explicit names/IPs, never *')
AUTO_ALLOWED_HOSTS = flag('AUTO_ALLOWED_HOSTS')
if AUTO_ALLOWED_HOSTS:
    # Exact local RFC1918 addresses, discovered afresh at every service start.
    # This does not accept arbitrary private addresses or public/VPN addresses.
    ALLOWED_HOSTS = list(dict.fromkeys(ALLOWED_HOSTS + ['127.0.0.1', 'localhost'] + local_lan_ipv4()))
INSTALLED_APPS = ['django.contrib.auth', 'django.contrib.contenttypes',
                  'django.contrib.sessions', 'django.contrib.messages',
                  'django.contrib.staticfiles', 'messenger']
MIDDLEWARE = ['django.middleware.security.SecurityMiddleware',
              'django.contrib.sessions.middleware.SessionMiddleware',
              'django.middleware.common.CommonMiddleware',
              'messenger.middleware.UploadGateMiddleware',
              'django.middleware.csrf.CsrfViewMiddleware',
              'django.contrib.auth.middleware.AuthenticationMiddleware',
              'django.contrib.messages.middleware.MessageMiddleware',
              'django.middleware.clickjacking.XFrameOptionsMiddleware']
# Authentication is evaluated inside UploadGate before CSRF parses multipart bodies.
ROOT_URLCONF = 'config.urls'
TEMPLATES = [{'BACKEND': 'django.template.backends.django.DjangoTemplates',
              'DIRS': [BASE_DIR / 'templates'], 'APP_DIRS': True,
              'OPTIONS': {'context_processors': [
                  'django.template.context_processors.request',
                  'django.contrib.auth.context_processors.auth',
                  'django.contrib.messages.context_processors.messages',
                  'messenger.access.navigation']}}]
WSGI_APPLICATION = 'config.wsgi.application'
DATABASES = {'default': {'ENGINE': 'django.db.backends.sqlite3',
                         'NAME': APP_DATA_DIR / 'db.sqlite3',
                         'OPTIONS': {'timeout': 30}}}
AUTH_PASSWORD_VALIDATORS = [
    {'NAME': 'django.contrib.auth.password_validation.UserAttributeSimilarityValidator'},
    {'NAME': 'django.contrib.auth.password_validation.MinimumLengthValidator'},
    {'NAME': 'django.contrib.auth.password_validation.CommonPasswordValidator'},
    {'NAME': 'django.contrib.auth.password_validation.NumericPasswordValidator'}]
LANGUAGE_CODE = 'zh-hans'
USE_I18N = True
USE_TZ = True
STATIC_URL = '/static/'
STATICFILES_DIRS = [BASE_DIR / 'static']
STATIC_ROOT = BASE_DIR / 'static-collected'
DEFAULT_AUTO_FIELD = 'django.db.models.BigAutoField'
LOGIN_URL = '/accounts/login/'
LOGIN_REDIRECT_URL = '/'
LOGOUT_REDIRECT_URL = '/drive/'
GATE_HASHES = {scope: os.environ.get(variable, '') for scope, variable in {
    'drive': 'DRIVE_DOWNLOAD_CODE_HASH', 'room1': 'ROOM_1_CODE_HASH',
    'room2': 'ROOM_2_CODE_HASH', 'room3': 'ROOM_3_CODE_HASH'}.items()}
GATE_TTL_SECONDS = 8 * 60 * 60
FILE_UPLOAD_HANDLERS = ['messenger.uploads.LimitedTemporaryUploadHandler']
FILE_UPLOAD_TEMP_DIR = APP_DATA_DIR / 'tmp'
FILE_UPLOAD_MAX_MEMORY_SIZE = 0
DATA_UPLOAD_MAX_MEMORY_SIZE = 1024 * 1024
DATA_UPLOAD_MAX_NUMBER_FILES = 20
DATA_UPLOAD_MAX_NUMBER_FIELDS = 30
MAX_REQUEST_SIZE = MAX_UPLOAD_SIZE + 1024 * 1024
SESSION_COOKIE_HTTPONLY = True
SESSION_COOKIE_SAMESITE = 'Lax'
SESSION_COOKIE_AGE = 60 * 60 * 24 * 14
CSRF_COOKIE_SAMESITE = 'Lax'
SESSION_COOKIE_SECURE = CSRF_COOKIE_SECURE = flag('COOKIE_SECURE')
SECURE_SSL_REDIRECT = flag('HTTPS_REDIRECT')
CSRF_TRUSTED_ORIGINS = [x.strip() for x in os.environ.get('CSRF_TRUSTED_ORIGINS', '').split(',') if x.strip()]
SECURE_CONTENT_TYPE_NOSNIFF = True
SECURE_REFERRER_POLICY = 'same-origin'
X_FRAME_OPTIONS = 'DENY'
LOGGING = {'version': 1, 'disable_existing_loggers': False,
           'formatters': {'standard': {'format': '{asctime} {levelname} {name} {message}', 'style': '{'}},
           'handlers': {'file': {'class': 'logging.handlers.RotatingFileHandler',
                                'filename': str(APP_DATA_DIR / 'logs' / 'app.log'),
                                'maxBytes': 2 * 1024 * 1024, 'backupCount': 3,
                                'encoding': 'utf-8', 'formatter': 'standard'}},
           'root': {'handlers': ['file'], 'level': 'INFO'}}
