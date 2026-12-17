from datetime import UTC, datetime, timedelta
import logging
import signal
import threading

from generator.config import GeneratorConfig
from generator.repository import ClickHouseRepository
from generator.retry import RetryError, RetryPolicy
from generator.simulation import GameWorldSimulator, diurnal_multiplier

logger = logging.getLogger(__name__)


def _setup_logging(level: str) -> None:
    logging.basicConfig(
        level=getattr(logging, level, logging.INFO),
        format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    )


def _run_backfill(
    sim: GameWorldSimulator,
    repo: ClickHouseRepository,
    retry: RetryPolicy,
    cfg: GeneratorConfig,
    stop_event: threading.Event,
) -> datetime:
    now = datetime.now(UTC)
    target_start = now - timedelta(hours=cfg.backfill_hours)
    last_ts = retry.execute(repo.max_event_timestamp)

    if last_ts is not None and last_ts >= target_start:
        next_ts = last_ts + timedelta(seconds=cfg.backfill_step_seconds)
        logger.info("В БД уже есть данные до %s, дозаполняем хвост", last_ts.isoformat())
    else:
        next_ts = target_start
        logger.info("Запуск бэкфилла истории за последние %d ч (с %s)", cfg.backfill_hours, next_ts.isoformat())

    total_rows = 0
    step = cfg.backfill_step_seconds

    while next_ts < now and not stop_event.is_set():
        remaining_steps = max(1, int((now - next_ts).total_seconds() // step))
        steps_in_batch = min(cfg.batch_size, remaining_steps)
        batch = sim.generate_batch(
            start_ts=next_ts,
            count=steps_in_batch,
            step_seconds=step,
            reference_start=target_start,
        )
        retry.execute(lambda b=batch: repo.insert_events(b))
        total_rows += len(batch)
        next_ts += timedelta(seconds=steps_in_batch * step)

    logger.info("Бэкфилл завершён: записано %d событий", total_rows)
    return max(next_ts, datetime.now(UTC))


def _run_realtime(
    sim: GameWorldSimulator,
    repo: ClickHouseRepository,
    retry: RetryPolicy,
    cfg: GeneratorConfig,
    stop_event: threading.Event,
) -> None:
    logger.info(
        "Переход в realtime-режим: интервал %.1f с, базовый батч %d",
        cfg.interval_seconds,
        cfg.batch_size,
    )
    ref_start = datetime.now(UTC)
    while not stop_event.is_set():
        now = datetime.now(UTC)
        # Размер realtime-батча зависит от времени суток
        scale = diurnal_multiplier(now)
        rt_count = max(10, int(min(cfg.batch_size, 60) * scale))
        step_sec = cfg.interval_seconds / max(rt_count, 1)

        batch = sim.generate_batch(
            start_ts=now,
            count=rt_count,
            step_seconds=step_sec,
            reference_start=ref_start,
        )
        retry.execute(lambda b=batch: repo.insert_events(b))
        logger.info("Realtime: вставлено %d событий (%s)", len(batch), now.strftime("%H:%M:%S"))
        stop_event.wait(cfg.interval_seconds)


def main() -> None:
    cfg = GeneratorConfig.from_env()
    _setup_logging(cfg.log_level)

    stop_event = threading.Event()

    def _handle_signal(signum: int, _frame: object) -> None:
        logger.info("Получен сигнал %d, завершаем работу...", signum)
        stop_event.set()

    signal.signal(signal.SIGINT, _handle_signal)
    signal.signal(signal.SIGTERM, _handle_signal)

    sim = GameWorldSimulator(
        seed=cfg.seed,
        anomaly_probability=cfg.anomaly_probability,
    )
    repo = ClickHouseRepository(cfg.clickhouse)
    retry = RetryPolicy(cfg.retry)

    try:
        logger.info("Загрузка справочников игроков (%d) и серверов (%d)...", len(sim.players), len(sim.servers))
        retry.execute(lambda: repo.seed_dimensions(sim.players, sim.servers))

        if not stop_event.is_set():
            _run_backfill(sim, repo, retry, cfg, stop_event)

        if not stop_event.is_set():
            _run_realtime(sim, repo, retry, cfg, stop_event)
    except RetryError as exc:
        logger.error("Критическая ошибка записи в ClickHouse: %s", exc)
        raise SystemExit(1) from exc
    finally:
        repo.close()
        logger.info("Генератор остановлен корректно.")


if __name__ == "__main__":
    main()
