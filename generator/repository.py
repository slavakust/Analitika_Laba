from datetime import UTC, datetime
from typing import Any

import clickhouse_connect

from generator.config import ClickHouseConfig
from generator.models import GameEvent, GameServer, Player

PLAYER_COLUMNS = [
    "player_id",
    "nickname",
    "registration_date",
    "account_tier",
    "country_code",
    "client_version",
]

SERVER_COLUMNS = [
    "server_id",
    "server_name",
    "region",
    "max_capacity",
    "server_type",
]

EVENT_COLUMNS = [
    "player_id",
    "server_id",
    "timestamp",
    "action",
    "score",
    "level",
    "session_id",
    "latency_ms",
    "actions_per_sec",
    "is_anomaly",
]


class ClickHouseRepository:
    def __init__(self, config: ClickHouseConfig) -> None:
        self._config = config
        self._client: Any | None = None

    def _conn(self) -> Any:
        if self._client is None:
            self._client = clickhouse_connect.get_client(
                host=self._config.host,
                port=self._config.port,
                username=self._config.user,
                password=self._config.password,
                database=self._config.database,
            )
        return self._client

    def close(self) -> None:
        if self._client is not None:
            self._client.close()
            self._client = None

    def seed_dimensions(self, players: list[Player], servers: list[GameServer]) -> None:
        """Идемпотентная загрузка справочников игроков и серверов."""
        client = self._conn()
        db = self._config.database

        existing_servers = client.command(f"SELECT count() FROM {db}.dim_game_servers")
        if int(existing_servers) == 0 and servers:
            server_rows = [
                (s.server_id, s.server_name, s.region, s.max_capacity, s.server_type)
                for s in servers
            ]
            client.insert(f"{db}.dim_game_servers", server_rows, column_names=SERVER_COLUMNS)

        existing_players = client.command(f"SELECT count() FROM {db}.dim_players")
        if int(existing_players) == 0 and players:
            player_rows = [
                (
                    p.player_id,
                    p.nickname,
                    p.registration_date,
                    p.account_tier,
                    p.country_code,
                    p.client_version,
                )
                for p in players
            ]
            client.insert(f"{db}.dim_players", player_rows, column_names=PLAYER_COLUMNS)

    def max_event_timestamp(self) -> datetime | None:
        db = self._config.database
        res = self._conn().query(f"SELECT max(timestamp), count() FROM {db}.fact_game_events")
        row = res.first_row
        if not row or int(row[1]) == 0:
            return None
        ts = row[0]
        if isinstance(ts, datetime) and ts.tzinfo is None:
            return ts.replace(tzinfo=UTC)
        return ts

    def insert_events(self, events: list[GameEvent]) -> None:
        if not events:
            return
        rows = [
            (
                e.player_id,
                e.server_id,
                e.timestamp,
                e.action,
                e.score,
                e.level,
                e.session_id,
                e.latency_ms,
                e.actions_per_sec,
                e.is_anomaly,
            )
            for e in events
        ]
        self._conn().insert(
            f"{self._config.database}.fact_game_events",
            rows,
            column_names=EVENT_COLUMNS,
        )
