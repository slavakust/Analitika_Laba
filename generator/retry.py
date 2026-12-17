import logging
import random
import time
from collections.abc import Callable
from typing import TypeVar

from generator.config import RetryConfig

logger = logging.getLogger(__name__)
T = TypeVar("T")


class RetryError(Exception):
    """Исключение при исчерпании всех попыток выполнения операции."""


class RetryPolicy:
    def __init__(
        self,
        config: RetryConfig,
        sleep: Callable[[float], None] = time.sleep,
        jitter: float = 0.15,
    ) -> None:
        self._config = config
        self._sleep = sleep
        self._jitter = jitter

    def execute(self, fn: Callable[[], T]) -> T:
        attempt = 0
        while True:
            try:
                return fn()
            except Exception as exc:
                attempt += 1
                if attempt >= self._config.max_attempts:
                    raise RetryError(
                        f"Операция не выполнена после {self._config.max_attempts} попыток"
                    ) from exc

                delay = self._next_delay(attempt)
                logger.warning(
                    "Ошибка на попытке %d/%d: %s. Повтор через %.2f с",
                    attempt,
                    self._config.max_attempts,
                    exc,
                    delay,
                )
                self._sleep(delay)

    def _next_delay(self, attempt: int) -> float:
        raw = self._config.base_delay * (self._config.backoff_factor ** (attempt - 1))
        capped = min(raw, self._config.max_delay)
        return max(0.0, capped * (1.0 + random.uniform(-self._jitter, self._jitter)))
