from datetime import date, datetime, timedelta
import math
import random
from uuid import UUID

from generator.models import GameEvent, GameServer, Player

ACTIONS = ("farm_gold", "kill", "quest_complete", "trade", "boss_hit", "death")
ACTION_WEIGHTS = (0.32, 0.24, 0.16, 0.11, 0.09, 0.08)

ACTION_SCORE_RANGE: dict[str, tuple[int, int]] = {
    "farm_gold": (25, 140),
    "kill": (80, 320),
    "quest_complete": (250, 900),
    "trade": (10, 200),
    "boss_hit": (150, 650),
    "death": (-120, -20),
}

REGION_BASE_LATENCY: dict[str, int] = {
    "RU-FarEast": 28,
    "RU-Central": 48,
    "ASIA-East": 62,
    "EU-Central": 85,
}

TIERS = ("Free", "Premium", "VIP")
TIER_WEIGHTS = (0.68, 0.24, 0.08)
COUNTRIES = ("RU", "KR", "CN", "DE", "US", "JP", "KZ")
CLIENT_VERSIONS = ("2.4.1", "2.4.2", "2.5.0")

NICK_PREFIXES = (
    "Shadow", "Iron", "Cyber", "Frost", "Storm", "Nova",
    "Vortex", "Crimson", "Apex", "Night", "Silver", "Blaze",
)
NICK_SUFFIXES = (
    "Wolf", "Fox", "Knight", "Sniper", "Mage", "Hunter",
    "Ghost", "Blade", "Drifter", "Pilot", "Ranger", "Hawk",
)


def diurnal_multiplier(ts: datetime) -> float:
    """Суточный коэффициент активности: пик около 20:00 UTC, минимум около 08:00 UTC."""
    hour = ts.hour + ts.minute / 60.0
    wave = 0.5 * (1.0 + math.sin(2.0 * math.pi * (hour - 14.0) / 24.0))
    return 0.25 + 0.75 * wave


def trend_multiplier(ts: datetime, reference_start: datetime) -> float:
    """Небольшой восходящий тренд активности (+6% за каждые 24 часа)."""
    elapsed_days = max(0.0, (ts - reference_start).total_seconds() / 86400.0)
    return 1.0 + 0.06 * elapsed_days


class GameWorldSimulator:
    def __init__(
        self,
        seed: int = 42,
        anomaly_probability: float = 0.015,
        players_count: int = 250,
    ) -> None:
        self._rng = random.Random(seed)
        self._anomaly_prob = anomaly_probability

        self.servers: list[GameServer] = self._build_servers()
        self.players: list[Player] = self._build_players(players_count)

        # Внутреннее состояние игроков: уровень, любимый сервер, текущая сессия
        self._player_levels: dict[int, int] = {}
        self._player_servers: dict[int, GameServer] = {}
        self._player_sessions: dict[int, UUID] = {}

        # Выделяем пул ботов (15 аккаунтов) и читеров-эксплойтеров (3 аккаунта)
        self._bot_ids: list[int] = [p.player_id for p in self.players[-18:-3]]
        self._exploiter_ids: list[int] = [p.player_id for p in self.players[-3:]]
        self._normal_ids: list[int] = [p.player_id for p in self.players[:-18]]

        for p in self.players:
            if p.player_id in self._exploiter_ids:
                self._player_levels[p.player_id] = self._rng.randint(1, 5)
            elif p.player_id in self._bot_ids:
                self._player_levels[p.player_id] = self._rng.randint(10, 22)
            else:
                self._player_levels[p.player_id] = self._rng.randint(5, 75)

            self._player_servers[p.player_id] = self._rng.choice(self.servers)
            self._player_sessions[p.player_id] = self._next_uuid()

    def _next_uuid(self) -> UUID:
        return UUID(int=self._rng.getrandbits(128), version=4)

    @staticmethod
    def _build_servers() -> list[GameServer]:
        return [
            GameServer(1, "Novik-PvP", "RU-FarEast", 5000, "PvP"),
            GameServer(2, "Ajax-PvE", "RU-Central", 8000, "PvE"),
            GameServer(3, "Russky-Hardcore", "ASIA-East", 4000, "PvP"),
            GameServer(4, "Continental-Hub", "EU-Central", 6000, "Tournament"),
        ]

    def _build_players(self, count: int) -> list[Player]:
        base_date = date(2025, 1, 1)
        players: list[Player] = []
        for idx in range(1, count + 1):
            player_id = 10000 + idx
            prefix = self._rng.choice(NICK_PREFIXES)
            suffix = self._rng.choice(NICK_SUFFIXES)
            nickname = f"{prefix}{suffix}_{idx:03d}"
            reg_date = base_date + timedelta(days=self._rng.randint(0, 600))
            tier = self._rng.choices(TIERS, weights=TIER_WEIGHTS, k=1)[0]
            country = self._rng.choice(COUNTRIES)
            version = self._rng.choice(CLIENT_VERSIONS)
            players.append(
                Player(
                    player_id=player_id,
                    nickname=nickname,
                    registration_date=reg_date,
                    account_tier=tier,
                    country_code=country,
                    client_version=version,
                )
            )
        return players

    def _is_bot_farm_window(self, ts: datetime) -> bool:
        """Ночное окно (03:00-03:45 UTC), когда активируется скоординированная ботоферма."""
        return ts.hour == 3 and ts.minute < 45

    def _sample_bot_event(self, ts: datetime) -> GameEvent:
        pid = self._rng.choice(self._bot_ids)
        # Ботоферма концентрируется на первом сервере (Novik-PvP)
        server = self.servers[0]
        level = self._player_levels[pid]
        score = self._rng.randint(180, 320)
        latency = self._rng.randint(2, 8)
        apm = round(self._rng.uniform(11.5, 18.5), 2)
        return GameEvent(
            player_id=pid,
            server_id=server.server_id,
            timestamp=ts,
            action="farm_gold",
            score=score,
            level=level,
            session_id=self._player_sessions[pid],
            latency_ms=latency,
            actions_per_sec=apm,
            is_anomaly=1,
        )

    def _sample_exploit_event(self, ts: datetime) -> GameEvent:
        pid = self._rng.choice(self._exploiter_ids)
        server = self._player_servers[pid]
        level = self._player_levels[pid]
        action = self._rng.choice(("boss_hit", "quest_complete"))
        score = self._rng.randint(25000, 85000)
        base_lat = REGION_BASE_LATENCY[server.region]
        latency = max(12, int(self._rng.gauss(base_lat, 10)))
        apm = round(self._rng.uniform(6.5, 10.5), 2)
        return GameEvent(
            player_id=pid,
            server_id=server.server_id,
            timestamp=ts,
            action=action,
            score=score,
            level=level,
            session_id=self._player_sessions[pid],
            latency_ms=latency,
            actions_per_sec=apm,
            is_anomaly=1,
        )

    def _sample_normal_event(self, ts: datetime) -> GameEvent:
        pid = self._rng.choice(self._normal_ids)
        # Изредка игрок начинает новую сессию или переходит на другой сервер
        if self._rng.random() < 0.02:
            self._player_sessions[pid] = self._next_uuid()
        if self._rng.random() < 0.05:
            self._player_servers[pid] = self._rng.choice(self.servers)

        server = self._player_servers[pid]
        level = self._player_levels[pid]
        action = self._rng.choices(ACTIONS, weights=ACTION_WEIGHTS, k=1)[0]

        lo, hi = ACTION_SCORE_RANGE[action]
        level_scale = 1.0 + level / 80.0
        if lo > 0:
            score = int(self._rng.randint(lo, hi) * level_scale)
        else:
            score = self._rng.randint(lo, hi)

        # Постепенная прогрессия уровня
        if action in ("quest_complete", "boss_hit") and level < 100 and self._rng.random() < 0.03:
            self._player_levels[pid] = level + 1

        base_lat = REGION_BASE_LATENCY[server.region]
        latency = max(12, min(280, int(self._rng.gauss(base_lat, 14))))
        apm = round(max(0.4, min(6.2, self._rng.gauss(2.6, 0.9))), 2)

        return GameEvent(
            player_id=pid,
            server_id=server.server_id,
            timestamp=ts,
            action=action,
            score=score,
            level=level,
            session_id=self._player_sessions[pid],
            latency_ms=latency,
            actions_per_sec=apm,
            is_anomaly=0,
        )

    def generate_event(self, ts: datetime) -> GameEvent:
        if self._is_bot_farm_window(ts) and self._rng.random() < 0.55:
            return self._sample_bot_event(ts)

        roll = self._rng.random()
        if roll < self._anomaly_prob * 0.35:
            return self._sample_exploit_event(ts)
        if roll < self._anomaly_prob:
            return self._sample_bot_event(ts)

        return self._sample_normal_event(ts)

    def generate_batch(
        self,
        start_ts: datetime,
        count: int,
        step_seconds: float,
        reference_start: datetime | None = None,
    ) -> list[GameEvent]:
        """Генерирует батч событий с учётом суточной сезонности и тренда."""
        ref = reference_start or start_ts
        events: list[GameEvent] = []
        current_ts = start_ts

        for _ in range(count):
            # В часы пик на один шаг времени приходится больше событий, ночью меньше
            intensity = diurnal_multiplier(current_ts) * trend_multiplier(current_ts, ref)
            sub_events = max(1, round(intensity * 2))
            if self._is_bot_farm_window(current_ts):
                sub_events += 2

            for k in range(sub_events):
                ev_ts = current_ts + timedelta(milliseconds=k * 120)
                events.append(self.generate_event(ev_ts))

            current_ts += timedelta(seconds=step_seconds)

        return events
