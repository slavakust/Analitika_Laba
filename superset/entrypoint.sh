#!/usr/bin/env bash
set -euo pipefail

echo "[superset] Применение миграций БД..."
superset db upgrade

echo "[superset] Создание администратора (${SUPERSET_ADMIN_USER:-admin})..."
superset fab create-admin \
    --username "${SUPERSET_ADMIN_USER:-admin}" \
    --firstname Admin \
    --lastname User \
    --email "${SUPERSET_ADMIN_EMAIL:-admin@example.com}" \
    --password "${SUPERSET_ADMIN_PASSWORD:-admin}" \
    >/dev/null 2>&1 || echo "[superset] Администратор уже существует"

echo "[superset] Инициализация ролей и прав..."
superset init

# Автопровижининг подключения ClickHouse и дашборда в фоне после поднятия HTTP-сервера
(/app/.venv/bin/python /app/provision_superset.py || echo "[superset] Провижининг завершился с предупреждением") &

echo "[superset] Запуск веб-сервера..."
exec /app/docker/entrypoints/run-server.sh "$@"
