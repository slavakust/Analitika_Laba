from dataclasses import dataclass
from datetime import date, datetime
from uuid import UUID


@dataclass(frozen=True)
class Player:
    player_id: int
    nickname: str
    registration_date: date
    account_tier: str
    country_code: str
    client_version: str


@dataclass(frozen=True)
class GameServer:
    server_id: int
    server_name: str
    region: str
    max_capacity: int
    server_type: str


@dataclass(frozen=True)
class GameEvent:
    player_id: int
    server_id: int
    timestamp: datetime
    action: str
    score: int
    level: int
    session_id: UUID
    latency_ms: int
    actions_per_sec: float
    is_anomaly: int
