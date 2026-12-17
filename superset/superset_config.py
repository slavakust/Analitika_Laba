import os

SECRET_KEY = os.getenv("SUPERSET_SECRET_KEY", "change_me_super_secret_key_for_game_analytics")

# Метаданные Superset в PostgreSQL
_pg_user = os.getenv("POSTGRES_USER", "superset")
_pg_pass = os.getenv("POSTGRES_PASSWORD", "superset")
_pg_host = os.getenv("POSTGRES_HOST", "postgres")
_pg_port = os.getenv("POSTGRES_PORT", "5432")
_pg_db = os.getenv("POSTGRES_DB", "superset")
SQLALCHEMY_DATABASE_URI = f"postgresql+psycopg2://{_pg_user}:{_pg_pass}@{_pg_host}:{_pg_port}/{_pg_db}"

# Кэширование в Redis
_redis_host = os.getenv("REDIS_HOST", "redis")
_redis_port = int(os.getenv("REDIS_PORT", "6379"))

CACHE_CONFIG = {
    "CACHE_TYPE": "RedisCache",
    "CACHE_DEFAULT_TIMEOUT": 300,
    "CACHE_KEY_PREFIX": "superset_",
    "CACHE_REDIS_HOST": _redis_host,
    "CACHE_REDIS_PORT": _redis_port,
    "CACHE_REDIS_DB": 0,
}

DATA_CACHE_CONFIG = {
    "CACHE_TYPE": "RedisCache",
    "CACHE_DEFAULT_TIMEOUT": 60,
    "CACHE_KEY_PREFIX": "superset_data_",
    "CACHE_REDIS_HOST": _redis_host,
    "CACHE_REDIS_PORT": _redis_port,
    "CACHE_REDIS_DB": 1,
}

FILTER_STATE_CACHE_CONFIG = {
    "CACHE_TYPE": "RedisCache",
    "CACHE_DEFAULT_TIMEOUT": 600,
    "CACHE_KEY_PREFIX": "superset_filter_",
    "CACHE_REDIS_HOST": _redis_host,
    "CACHE_REDIS_PORT": _redis_port,
    "CACHE_REDIS_DB": 2,
}

EXPLORE_FORM_DATA_CACHE_CONFIG = {
    "CACHE_TYPE": "RedisCache",
    "CACHE_DEFAULT_TIMEOUT": 600,
    "CACHE_KEY_PREFIX": "superset_explore_",
    "CACHE_REDIS_HOST": _redis_host,
    "CACHE_REDIS_PORT": _redis_port,
    "CACHE_REDIS_DB": 3,
}

RATELIMIT_STORAGE_URI = f"redis://{_redis_host}:{_redis_port}/4"
WTF_CSRF_ENABLED = True
TALISMAN_ENABLED = False
