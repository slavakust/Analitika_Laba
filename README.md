# Система сбора и потокового анализа игровой телеметрии

End-to-end пайплайн потоковой аналитики на базе **ClickHouse**, **Apache Superset** и **Jupyter Notebook**.

**Предметная область:** игровая статистика онлайн-игры (события игроков на серверах разных регионов) с задачей мониторинга нагрузки и выявления аномалий: ночных скоординированных ботоферм и score-эксплойтов.

---

## Архитектура

```mermaid
flowchart LR
    GEN[Python-генератор<br/>backfill + realtime] -->|HTTP batch INSERT| CH[(ClickHouse<br/>fact_game_events + dim_*)]
    CH -->|Materialized Views<br/>AggregatingMergeTree| MV[(Агрегаты:<br/>minutely / 10min / daily)]
    MV -->|clickhousedb://| SUP[Apache Superset<br/>Дашборд + фильтры]
    CH --> JUP[Jupyter Notebook<br/>Анализ и аномалии]
    MV --> JUP
    PG[(PostgreSQL<br/>метаданные)] --- SUP
    RD[(Redis<br/>кэш)] --- SUP
```

### Модель данных (Star Schema)

- **`dim_players`** (`ReplacingMergeTree`) — справочник игроков (`player_id`, `nickname`, `registration_date`, `account_tier`, `country_code`, `client_version`).
- **`dim_game_servers`** (`ReplacingMergeTree`) — справочник серверов (`server_id`, `server_name`, `region`, `max_capacity`, `server_type`).
- **`fact_game_events`** (`MergeTree`, партиционирование `toYYYYMM(timestamp)`) — поток событий (`player_id`, `server_id`, `timestamp`, `action`, `score`, `level`, `session_id`, `latency_ms`, `actions_per_sec`, `is_anomaly`).
- **Materialized Views (`AggregatingMergeTree`):**
  - `gameplay_minutely_mv` -> `gameplay_minutely_agg`: поминутная активность, сумма очков, уникальный онлайн и аномалии.
  - `bot_detector_10min_mv` -> `bot_detector_10min_agg`: 10-минутные окна со средним пингом и APM для детекции ботоферм.
  - `player_daily_leaderboard_mv` -> `player_daily_leaderboard_agg`: суточные агрегаты игроков для Top-N и поиска score-эксплойтов.

---

## Запуск

1. Скопируйте файл переменных окружения:
   ```bash
   cp .env.example .env
   ```
2. Поднимите всю систему одной командой:
   ```bash
   docker compose up -d --build
   ```

При старте автоматически выполняются:
- инициализация БД, таблиц и Materialized Views в ClickHouse (`clickhouse/init/01_init.sql`);
- загрузка справочников, бэкфилл истории за 48 часов и переход генератора в realtime-режим;
- миграции метабазы Superset в PostgreSQL, создание администратора, подключение ClickHouse и провижининг дашборда с 5 визуализациями и фильтрами.

---

## Сервисы, порты и доступы по умолчанию

| Сервис | URL / Порт | Логин / Токен | Пароль |
|---|---|---|---|
| Apache Superset | http://localhost:8088 | `admin` | `admin` |
| Jupyter Notebook | http://localhost:8888 | токен: `analytics` | — |
| ClickHouse HTTP | http://localhost:8123 | `default` | `clickhouse` |
| ClickHouse Native | `localhost:9000` | `default` | `clickhouse` |
| PostgreSQL (внутр.) | `postgres:5432` | `superset` | `superset` |
| Redis (внутр.) | `redis:6379` | — | — |

Все учётные данные и параметры генерации задаются через `.env`.

---

## Проверка работы на защите

1. **Проверить данные и Materialized View в ClickHouse:**
   ```bash
   docker exec clickhouse clickhouse-client --password clickhouse -q "
     SELECT count() AS events, sum(is_anomaly) AS anomalies FROM game_analytics.fact_game_events;
     SELECT count() AS mv_rows FROM game_analytics.gameplay_minutely_agg;
   "
   ```
2. **Открыть дашборд в Superset:** `http://localhost:8088/superset/dashboard/game-telemetry-anticheat/` (дашборд использует данные из `gameplay_minutely_agg` и `player_daily_leaderboard_agg`, доступны фильтры по серверу и времени).
3. **Запустить анализ в Jupyter:** открыть `http://localhost:8888/?token=analytics` -> `work/game_analytics.ipynb` -> `Run All`.
4. **Проверить сохранность данных после перезапуска (volumes):**
   ```bash
   docker compose down
   docker compose up -d
   ```
   После рестарта данные в ClickHouse и дашборд в Superset сохраняются.

---

## Локальные тесты генератора

```bash
python -m unittest discover -v
```

---

## Скриншоты

> После первого запуска `docker compose up -d --build` добавьте сюда скриншоты:
> - `docs/screenshots/superset_dashboard.png` — дашборд в Apache Superset с активным фильтром;
> - `docs/screenshots/jupyter_charts.png` — графики из `notebooks/game_analytics.ipynb`.
