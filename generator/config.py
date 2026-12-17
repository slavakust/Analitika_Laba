from dataclasses import dataclass
import os


def _env_int(name: str, default: int) -> int:
    return int(os.getenv(name, str(default)))


def _env_float(name: str, default: float) -> float:
    return float(os.getenv(name, str(default)))


@dataclass(frozen=True)
class ClickHouseConfig:
    host: str
    port: int
    database: str
    user: str
    password: str


@dataclass(frozen=True)
class RetryConfig:
    max_attempts: int
    base_delay: float
    max_delay: float
    backoff_factor: float


@dataclass(frozen=True)
class GeneratorConfig:
    seed: int
    batch_size: int
    interval_seconds: float
    backfill_hours: int
    backfill_step_seconds: int
    anomaly_probability: float
    log_level: str
    clickhouse: ClickHouseConfig
    retry: RetryConfig

    @classmethod
    def from_env(cls) -> "GeneratorConfig":
        return cls(
            seed=_env_int("GENERATOR_SEED", 42),
            batch_size=_env_int("GENERATOR_BATCH_SIZE", 200),
            interval_seconds=_env_float("GENERATOR_INTERVAL_SECONDS", 1.5),
            backfill_hours=_env_int("GENERATOR_BACKFILL_HOURS", 48),
            backfill_step_seconds=_env_int("GENERATOR_BACKFILL_STEP_SECONDS", 10),
            anomaly_probability=_env_float("GENERATOR_ANOMALY_PROBABILITY", 0.015),
            log_level=os.getenv("GENERATOR_LOG_LEVEL", "INFO").upper(),
            clickhouse=ClickHouseConfig(
                host=os.getenv("CLICKHOUSE_HOST", "clickhouse"),
                port=_env_int("CLICKHOUSE_PORT", 8123),
                database=os.getenv("CLICKHOUSE_DATABASE", "game_analytics"),
                user=os.getenv("CLICKHOUSE_USER", "default"),
                password=os.getenv("CLICKHOUSE_PASSWORD", "clickhouse"),
            ),
            retry=RetryConfig(
                max_attempts=_env_int("GENERATOR_RETRY_MAX_ATTEMPTS", 8),
                base_delay=_env_float("GENERATOR_RETRY_BASE_DELAY_SECONDS", 1.0),
                max_delay=_env_float("GENERATOR_RETRY_MAX_DELAY_SECONDS", 30.0),
                backoff_factor=_env_float("GENERATOR_RETRY_BACKOFF_FACTOR", 2.0),
            ),
        )
