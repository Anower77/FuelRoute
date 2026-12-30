"""
Django settings for FuelRoute backend.

Configuration is loaded from environment variables (and `backend/.env` in local
development via python-dotenv).
"""

import os
from pathlib import Path

from dotenv import load_dotenv

# Build paths inside the project like this: BASE_DIR / 'subdir'.
BASE_DIR = Path(__file__).resolve().parent.parent

# Load environment variables from backend/.env if present
load_dotenv(BASE_DIR / '.env')

SECRET_KEY = os.environ.get(
    'DJANGO_SECRET_KEY',
    'django-insecure-local-dev-fallback-key',
)

DEBUG = os.environ.get('DJANGO_DEBUG', 'False').lower() in ('true', '1', 'yes')

ALLOWED_HOSTS = [
    host.strip()
    for host in os.environ.get('DJANGO_ALLOWED_HOSTS', 'localhost,127.0.0.1').split(',')
    if host.strip()
]

# Trust reverse-proxy headers (Caddy / Nginx) for HTTPS & Host forwarding
USE_X_FORWARDED_HOST = True
SECURE_PROXY_SSL_HEADER = ('HTTP_X_FORWARDED_PROTO', 'https')


# Application definition

INSTALLED_APPS = [
    'django.contrib.admin',
    'django.contrib.auth',
    'django.contrib.contenttypes',
    'django.contrib.sessions',
    'django.contrib.messages',
    'django.contrib.staticfiles',
    # Third-party apps
    'corsheaders',
    'rest_framework',
    # FuelRoute domain & API apps
    'apps.stations.apps.StationsConfig',
    'apps.routing.apps.RoutingConfig',
    'apps.optimization.apps.OptimizationConfig',
    'apps.api.apps.ApiConfig',
]

MIDDLEWARE = [
    'django.middleware.security.SecurityMiddleware',
    'whitenoise.middleware.WhiteNoiseMiddleware',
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


# Database — PostgreSQL
# https://docs.djangoproject.com/en/6.1/ref/settings/#databases

DATABASES = {
    'default': {
        'ENGINE': 'django.db.backends.postgresql',
        'NAME': os.environ.get('POSTGRES_DB', 'fuelroute'),
        'USER': os.environ.get('POSTGRES_USER', 'fuelroute_user'),
        'PASSWORD': os.environ.get('POSTGRES_PASSWORD', 'fuelroute_dev_password'),
        'HOST': os.environ.get('POSTGRES_HOST', 'localhost'),
        'PORT': os.environ.get('POSTGRES_PORT', '5432'),
    }
}


# Shared Cache — PostgreSQL DatabaseCache (shared across Gunicorn workers)
CACHES = {
    'default': {
        'BACKEND': os.environ.get(
            'DJANGO_CACHE_BACKEND',
            'django.core.cache.backends.db.DatabaseCache',
        ),
        'LOCATION': os.environ.get(
            'DJANGO_CACHE_LOCATION',
            'fuelroute_api_cache',
        ),
        'TIMEOUT': int(os.environ.get('ROUTING_ROUTE_CACHE_TTL', '3600')),
        'OPTIONS': {
            'MAX_ENTRIES': int(os.environ.get('DJANGO_CACHE_MAX_ENTRIES', '10000')),
        },
    }
}


# Password validation
# https://docs.djangoproject.com/en/6.1/ref/settings/#auth-password-validators

AUTH_PASSWORD_VALIDATORS = [
    {
        'NAME': 'django.contrib.auth.password_validation.UserAttributeSimilarityValidator',
    },
    {
        'NAME': 'django.contrib.auth.password_validation.MinimumLengthValidator',
    },
    {
        'NAME': 'django.contrib.auth.password_validation.CommonPasswordValidator',
    },
    {
        'NAME': 'django.contrib.auth.password_validation.NumericPasswordValidator',
    },
]


# Internationalization
# https://docs.djangoproject.com/en/6.1/topics/i18n/

LANGUAGE_CODE = 'en-us'

TIME_ZONE = 'UTC'

USE_I18N = True

USE_TZ = True


# Static files (CSS, JavaScript, Images)
# https://docs.djangoproject.com/en/6.1/howto/static-files/

STATIC_URL = '/static/'
STATIC_ROOT = BASE_DIR / 'staticfiles'

STORAGES = {
    'default': {
        'BACKEND': 'django.core.files.storage.FileSystemStorage',
    },
    'staticfiles': {
        'BACKEND': 'whitenoise.storage.CompressedStaticFilesStorage',
    },
}

DEFAULT_AUTO_FIELD = 'django.db.models.BigAutoField'


# CORS & CSRF Configuration
CORS_ALLOWED_ORIGINS = [
    origin.strip()
    for origin in os.environ.get(
        'CORS_ALLOWED_ORIGINS',
        'http://localhost:5173,http://127.0.0.1:5173',
    ).split(',')
    if origin.strip()
]

CSRF_TRUSTED_ORIGINS = [
    origin.strip()
    for origin in os.environ.get('DJANGO_CSRF_TRUSTED_ORIGINS', '').split(',')
    if origin.strip()
] or [
    f'https://{host}'
    for host in ALLOWED_HOSTS
    if host not in ('*', 'localhost', '127.0.0.1', 'backend')
]


# Django REST Framework Configuration
REST_FRAMEWORK = {
    'DEFAULT_RENDERER_CLASSES': [
        'rest_framework.renderers.JSONRenderer',
        'rest_framework.renderers.BrowsableAPIRenderer',
    ],
}


# Geocoding Pipeline Configuration (never invoked during normal API requests)
GEOCODING_PROVIDER = os.environ.get('GEOCODING_PROVIDER', 'nominatim')
GEOCODING_BASE_URL = os.environ.get(
    'GEOCODING_BASE_URL',
    'https://nominatim.openstreetmap.org/search',
)
GEOCODING_USER_AGENT = os.environ.get(
    'GEOCODING_USER_AGENT',
    'FuelRoute/0.2 (contact: engineering@fuelroute.local)',
)
GEOCODING_RATE_LIMIT_SECONDS = float(
    os.environ.get('GEOCODING_RATE_LIMIT_SECONDS', '1.1')
)
GEOCODING_TIMEOUT_SECONDS = float(
    os.environ.get('GEOCODING_TIMEOUT_SECONDS', '10.0')
)
GEOCODING_API_KEY = os.environ.get('GEOCODING_API_KEY', '')


# OpenRouteService Routing & Geocoding Configuration (Phase 3)
ORS_API_KEY = os.environ.get('ORS_API_KEY', '')
ORS_BASE_URL = os.environ.get(
    'ORS_BASE_URL',
    'https://api.heigit.org/openrouteservice',
)
ORS_GEOCODE_URL = os.environ.get(
    'ORS_GEOCODE_URL',
    'https://api.heigit.org/pelias/v1/search',
)
ORS_PROFILE = os.environ.get('ORS_PROFILE', 'driving-car')
ORS_TIMEOUT_SECONDS = float(os.environ.get('ORS_TIMEOUT_SECONDS', '15.0'))
ROUTING_GEOCODE_CACHE_TTL = int(
    os.environ.get('ROUTING_GEOCODE_CACHE_TTL', '604800')
)
ROUTING_ROUTE_CACHE_TTL = int(
    os.environ.get('ROUTING_ROUTE_CACHE_TTL', '3600')
)

# Geospatial Route Corridor Matching Configuration (Phase 4)
DEFAULT_CORRIDOR_MILES = float(
    os.environ.get('DEFAULT_CORRIDOR_MILES', '5.0')
)
MAX_CORRIDOR_MILES = float(
    os.environ.get('MAX_CORRIDOR_MILES', '50.0')
)

# Vehicle & Fuel Optimization Configuration (Phase 5)
VEHICLE_MAX_RANGE_MILES = float(
    os.environ.get('VEHICLE_MAX_RANGE_MILES', '500.0')
)
VEHICLE_FUEL_EFFICIENCY_MPG = float(
    os.environ.get('VEHICLE_FUEL_EFFICIENCY_MPG', '10.0')
)
FUEL_OPTIMIZATION_STOP_PENALTY_USD = float(
    os.environ.get('FUEL_OPTIMIZATION_STOP_PENALTY_USD', '2.0')
)
FRONTEND_BASE_URL = os.environ.get(
    'FRONTEND_BASE_URL',
    'http://localhost:5173',
).rstrip('/')
