from datetime import UTC, datetime
import unittest

from generator.config import RetryConfig
from generator.retry import RetryError, RetryPolicy
from generator.simulation import GameWorldSimulator, diurnal_multiplier


class TestGenerator(unittest.TestCase):
    def test_diurnal_seasonality_peak_evening_vs_morning(self) -> None:
        evening = datetime(2026, 12, 10, 20, 0, tzinfo=UTC)
        morning = datetime(2026, 12, 10, 8, 0, tzinfo=UTC)
        self.assertGreater(diurnal_multiplier(evening), diurnal_multiplier(morning) * 3.0)

    def test_simulator_determinism_with_same_seed(self) -> None:
        ts = datetime(2026, 12, 10, 15, 0, tzinfo=UTC)
        sim_a = GameWorldSimulator(seed=123, anomaly_probability=0.05)
        sim_b = GameWorldSimulator(seed=123, anomaly_probability=0.05)

        batch_a = sim_a.generate_batch(ts, count=20, step_seconds=5)
        batch_b = sim_b.generate_batch(ts, count=20, step_seconds=5)

        self.assertEqual(len(batch_a), len(batch_b))
        self.assertEqual(
            [(e.player_id, e.action, e.score, e.is_anomaly) for e in batch_a],
            [(e.player_id, e.action, e.score, e.is_anomaly) for e in batch_b],
        )

    def test_bot_farm_window_generates_anomalies(self) -> None:
        night_ts = datetime(2026, 12, 10, 3, 10, tzinfo=UTC)
        sim = GameWorldSimulator(seed=42, anomaly_probability=0.015)
        batch = sim.generate_batch(night_ts, count=50, step_seconds=10)

        anomalies = [e for e in batch if e.is_anomaly == 1]
        self.assertGreater(len(anomalies), 10)
        self.assertTrue(
            any(
                e.action == "farm_gold" and e.latency_ms <= 8 and e.actions_per_sec >= 11.5
                for e in anomalies
            )
        )

    def test_retry_policy_succeeds_after_transient_failures(self) -> None:
        calls = {"n": 0}
        sleeps: list[float] = []

        def flaky() -> str:
            calls["n"] += 1
            if calls["n"] < 3:
                raise ConnectionError("db unavailable")
            return "ok"

        policy = RetryPolicy(
            RetryConfig(max_attempts=5, base_delay=0.1, max_delay=1.0, backoff_factor=2.0),
            sleep=sleeps.append,
            jitter=0.0,
        )
        self.assertEqual(policy.execute(flaky), "ok")
        self.assertEqual(sleeps, [0.1, 0.2])

    def test_retry_policy_raises_after_exhaustion(self) -> None:
        policy = RetryPolicy(
            RetryConfig(max_attempts=3, base_delay=0.05, max_delay=0.5, backoff_factor=2.0),
            sleep=lambda _: None,
        )
        with self.assertRaises(RetryError):
            policy.execute(lambda: 1 / 0)


if __name__ == "__main__":
    unittest.main()
