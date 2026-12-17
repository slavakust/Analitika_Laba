CREATE DATABASE IF NOT EXISTS game_analytics;

-- Справочник игроков
CREATE TABLE IF NOT EXISTS game_analytics.dim_players
(
    player_id         UInt64,
    nickname          String,
    registration_date Date,
    account_tier      LowCardinality(String),
    country_code      FixedString(2),
    client_version    LowCardinality(String)
)
ENGINE = ReplacingMergeTree()
ORDER BY player_id;

-- Справочник игровых серверов
CREATE TABLE IF NOT EXISTS game_analytics.dim_game_servers
(
    server_id    UInt32,
    server_name  String,
    region       LowCardinality(String),
    max_capacity UInt32,
    server_type  LowCardinality(String)
)
ENGINE = ReplacingMergeTree()
ORDER BY server_id;

-- Таблица фактов: поток игровых событий
-- Зерно: одно атомарное действие игрока на сервере в конкретный момент времени
CREATE TABLE IF NOT EXISTS game_analytics.fact_game_events
(
    player_id       UInt64,
    server_id       UInt32,
    timestamp       DateTime64(3, 'UTC'),
    action          LowCardinality(String),
    score           Int32,
    level           UInt16,
    session_id      UUID,
    latency_ms      UInt16,
    actions_per_sec Float32,
    is_anomaly      UInt8
)
ENGINE = MergeTree()
PARTITION BY toYYYYMM(timestamp)
ORDER BY (server_id, action, timestamp, player_id);

-- ============================================================================
-- Materialized View 1: поминутная оперативная телеметрия онлайна и активности
-- ============================================================================
CREATE TABLE IF NOT EXISTS game_analytics.gameplay_minutely_agg
(
    minute         DateTime('UTC'),
    server_id      UInt32,
    action         LowCardinality(String),
    events_count   AggregateFunction(count, UInt64),
    total_score    AggregateFunction(sum, Int64),
    unique_players AggregateFunction(uniq, UInt64),
    anomaly_count  AggregateFunction(sum, UInt64)
)
ENGINE = AggregatingMergeTree()
PARTITION BY toYYYYMM(minute)
ORDER BY (server_id, action, minute);

CREATE MATERIALIZED VIEW IF NOT EXISTS game_analytics.gameplay_minutely_mv
TO game_analytics.gameplay_minutely_agg
AS
SELECT
    toStartOfMinute(timestamp)          AS minute,
    server_id,
    action,
    countState(toUInt64(1))             AS events_count,
    sumState(toInt64(score))            AS total_score,
    uniqState(player_id)                AS unique_players,
    sumState(toUInt64(is_anomaly))      AS anomaly_count
FROM game_analytics.fact_game_events
GROUP BY minute, server_id, action;

-- ============================================================================
-- Materialized View 2: детектор ботоферм (10-минутные окна по серверам)
-- ============================================================================
CREATE TABLE IF NOT EXISTS game_analytics.bot_detector_10min_agg
(
    ten_minutes     DateTime('UTC'),
    server_id       UInt32,
    events_count    AggregateFunction(count, UInt64),
    avg_latency_ms  AggregateFunction(avg, UInt16),
    avg_apm         AggregateFunction(avg, Float32),
    max_apm         AggregateFunction(max, Float32),
    anomaly_count   AggregateFunction(sum, UInt64),
    unique_sessions AggregateFunction(uniqExact, UUID)
)
ENGINE = AggregatingMergeTree()
PARTITION BY toYYYYMM(ten_minutes)
ORDER BY (server_id, ten_minutes);

CREATE MATERIALIZED VIEW IF NOT EXISTS game_analytics.bot_detector_10min_mv
TO game_analytics.bot_detector_10min_agg
AS
SELECT
    toStartOfInterval(timestamp, INTERVAL 10 MINUTE) AS ten_minutes,
    server_id,
    countState(toUInt64(1))                          AS events_count,
    avgState(latency_ms)                             AS avg_latency_ms,
    avgState(actions_per_sec)                        AS avg_apm,
    maxState(actions_per_sec)                        AS max_apm,
    sumState(toUInt64(is_anomaly))                   AS anomaly_count,
    uniqExactState(session_id)                       AS unique_sessions
FROM game_analytics.fact_game_events
GROUP BY ten_minutes, server_id;

-- ============================================================================
-- Materialized View 3: суточный лидерборд игроков и поиск score-эксплойтов
-- ============================================================================
CREATE TABLE IF NOT EXISTS game_analytics.player_daily_leaderboard_agg
(
    event_date       Date,
    player_id        UInt64,
    max_level        AggregateFunction(max, UInt16),
    total_score      AggregateFunction(sum, Int64),
    max_single_score AggregateFunction(max, Int32),
    events_count     AggregateFunction(count, UInt64),
    anomaly_count    AggregateFunction(sum, UInt64)
)
ENGINE = AggregatingMergeTree()
PARTITION BY toYYYYMM(event_date)
ORDER BY (player_id, event_date);

CREATE MATERIALIZED VIEW IF NOT EXISTS game_analytics.player_daily_leaderboard_mv
TO game_analytics.player_daily_leaderboard_agg
AS
SELECT
    toDate(timestamp)              AS event_date,
    player_id,
    maxState(level)                AS max_level,
    sumState(toInt64(score))       AS total_score,
    maxState(score)                AS max_single_score,
    countState(toUInt64(1))        AS events_count,
    sumState(toUInt64(is_anomaly)) AS anomaly_count
FROM game_analytics.fact_game_events
GROUP BY event_date, player_id;
