#!/usr/bin/env python3
"""Идемпотентный провижининг ClickHouse-подключения, датасетов, чартов и дашборда в Superset."""
import http.cookiejar
import json
import os
import sys
import time
import urllib.error
import urllib.request

BASE = os.getenv("SUPERSET_BASE", "http://localhost:8088/api/v1")
HEALTH_URL = os.getenv("SUPERSET_HEALTH_URL", "http://localhost:8088/health")
ADMIN_USER = os.getenv("SUPERSET_ADMIN_USER", "admin")
ADMIN_PASSWORD = os.getenv("SUPERSET_ADMIN_PASSWORD", "admin")

CH_HOST = os.getenv("CLICKHOUSE_HOST", "clickhouse")
CH_PORT = os.getenv("CLICKHOUSE_PORT", "8123")
CH_USER = os.getenv("CLICKHOUSE_USER", "default")
CH_PASS = os.getenv("CLICKHOUSE_PASSWORD", "clickhouse")
CH_DB = os.getenv("CLICKHOUSE_DATABASE", "game_analytics")
CH_DB_NAME = "ClickHouse"
CH_URI = f"clickhousedb://{CH_USER}:{CH_PASS}@{CH_HOST}:{CH_PORT}/{CH_DB}"

DASHBOARD_TITLE = "Игровая телеметрия и античит"
DASHBOARD_SLUG = "game-telemetry-anticheat"

_OPENER = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar()))
_TOKEN = None
_CSRF = None


def wait_for_superset(timeout_sec: int = 120) -> None:
    deadline = time.time() + timeout_sec
    while time.time() < deadline:
        try:
            with urllib.request.urlopen(HEALTH_URL, timeout=5) as resp:
                if resp.status == 200:
                    return
        except Exception:
            pass
        time.sleep(2)
    sys.exit("[provision] Superset не ответил на /health за отведённое время")


def _headers() -> dict[str, str]:
    headers = {"Content-Type": "application/json"}
    if _TOKEN:
        headers["Authorization"] = f"Bearer {_TOKEN}"
    if _CSRF:
        headers["X-CSRFToken"] = _CSRF
    return headers


def req(method: str, path: str, payload: dict | None = None) -> tuple[int, dict]:
    body = json.dumps(payload).encode("utf-8") if payload is not None else None
    request = urllib.request.Request(BASE + path, data=body, headers=_headers(), method=method)
    try:
        with _OPENER.open(request, timeout=30) as resp:
            raw = resp.read().decode("utf-8") or "{}"
            return resp.status, json.loads(raw)
    except urllib.error.HTTPError as exc:
        raw = exc.read().decode("utf-8") or "{}"
        try:
            return exc.code, json.loads(raw)
        except Exception:
            return exc.code, {"raw": raw}


def login() -> None:
    global _TOKEN, _CSRF
    code, data = req(
        "POST",
        "/security/login",
        {"username": ADMIN_USER, "password": ADMIN_PASSWORD, "provider": "db", "refresh": True},
    )
    if code != 200:
        sys.exit(f"[provision] Ошибка входа в Superset API: {code} {data}")
    _TOKEN = data["access_token"]
    code, csrf_data = req("GET", "/security/csrf_token/")
    if code == 200 and isinstance(csrf_data, dict):
        _CSRF = csrf_data.get("result")


def ensure_database() -> int:
    code, data = req("GET", "/database/?q=(page_size:100)")
    for item in data.get("result", []):
        if item.get("database_name") == CH_DB_NAME:
            print(f"[provision] Подключение '{CH_DB_NAME}' уже существует (id={item['id']})")
            return item["id"]

    payload = {
        "database_name": CH_DB_NAME,
        "sqlalchemy_uri": CH_URI,
        "expose_in_sqllab": True,
        "allow_ctas": True,
        "allow_run_async": False,
        "configuration_method": "sqlalchemy_form",
    }
    code, data = req("POST", "/database/", payload)
    if code not in (200, 201):
        sys.exit(f"[provision] Не удалось создать подключение ClickHouse: {code} {data}")
    db_id = data["id"]
    print(f"[provision] Создано подключение '{CH_DB_NAME}' (id={db_id})")
    return db_id


def ensure_dataset(db_id: int, table_name: str, sql: str) -> int:
    code, data = req("GET", "/dataset/?q=(page_size:200)")
    for item in data.get("result", []):
        if item.get("table_name") == table_name:
            print(f"[provision] Датасет '{table_name}' уже есть (id={item['id']})")
            return item["id"]

    payload = {
        "database": db_id,
        "schema": CH_DB,
        "table_name": table_name,
        "sql": sql,
        "is_managed_externally": False,
    }
    code, data = req("POST", "/dataset/", payload)
    if code not in (200, 201):
        sys.exit(f"[provision] Не удалось создать датасет '{table_name}': {code} {data}")
    ds_id = data["id"]
    print(f"[provision] Создан датасет '{table_name}' (id={ds_id})")
    return ds_id


def ensure_chart(slice_name: str, viz_type: str, ds_id: int, params: dict) -> int:
    code, data = req("GET", "/chart/?q=(page_size:500)")
    for item in data.get("result", []):
        if item.get("slice_name") == slice_name:
            print(f"[provision] Чарт '{slice_name}' уже есть (id={item['id']})")
            return item["id"]

    payload = {
        "slice_name": slice_name,
        "viz_type": viz_type,
        "datasource_id": ds_id,
        "datasource_type": "table",
        "params": json.dumps(params, ensure_ascii=False),
    }
    code, data = req("POST", "/chart/", payload)
    if code not in (200, 201):
        sys.exit(f"[provision] Не удалось создать чарт '{slice_name}': {code} {data}")
    cid = data["id"]
    print(f"[provision] Создан чарт '{slice_name}' (id={cid})")
    return cid


def sql_metric(expr: str, label: str) -> dict:
    return {"expressionType": "SQL", "sqlExpression": expr, "label": label}


def build_position(charts: dict[str, int]) -> dict:
    def chart_node(cid: int, name: str, width: int, height: int) -> dict:
        return {
            "children": [],
            "id": f"CHART-{cid}",
            "type": "CHART",
            "meta": {"width": width, "height": height, "sliceId": cid, "sliceName": name, "chartId": cid},
        }

    def col_node(col_id: str, cid: int, width: int) -> dict:
        return {
            "children": [f"CHART-{cid}"],
            "id": f"COLUMN-{col_id}",
            "type": "COLUMN",
            "meta": {"width": width, "background": "BACKGROUND_TRANSPARENT"},
        }

    c_total = charts["Всего событий (MV)"]
    c_anom = charts["Аномалий (боты и эксплойты)"]
    c_ts = charts["Поминутная активность по серверам (MV)"]
    c_pie = charts["Распределение игровых действий (MV)"]
    c_top = charts["Топ-15 игроков и аномалии (MV)"]

    return {
        "DASHBOARD_VERSION_KEY": "v2",
        "ROOT_ID": {"children": ["GRID_ID"], "id": "ROOT_ID", "type": "ROOT"},
        "HEADER_ID": {
            "id": "HEADER_ID",
            "type": "HEADER",
            "meta": {"text": DASHBOARD_TITLE, "background": "BACKGROUND_TRANSPARENT"},
        },
        "GRID_ID": {
            "children": ["ROW-KPI", "ROW-MAIN", "ROW-TOP"],
            "id": "GRID_ID",
            "type": "GRID",
            "meta": {"width": 12, "chartConfiguration": {}},
        },
        "ROW-KPI": {
            "children": ["COLUMN-KPI1", "COLUMN-KPI2"],
            "id": "ROW-KPI",
            "type": "ROW",
            "meta": {"background": "BACKGROUND_TRANSPARENT"},
        },
        "ROW-MAIN": {
            "children": ["COLUMN-TS", "COLUMN-PIE"],
            "id": "ROW-MAIN",
            "type": "ROW",
            "meta": {"background": "BACKGROUND_TRANSPARENT"},
        },
        "ROW-TOP": {
            "children": ["COLUMN-TOP"],
            "id": "ROW-TOP",
            "type": "ROW",
            "meta": {"background": "BACKGROUND_TRANSPARENT"},
        },
        "COLUMN-KPI1": col_node("KPI1", c_total, 6),
        "COLUMN-KPI2": col_node("KPI2", c_anom, 6),
        "COLUMN-TS": col_node("TS", c_ts, 8),
        "COLUMN-PIE": col_node("PIE", c_pie, 4),
        "COLUMN-TOP": col_node("TOP", c_top, 12),
        f"CHART-{c_total}": chart_node(c_total, "Всего событий (MV)", 6, 18),
        f"CHART-{c_anom}": chart_node(c_anom, "Аномалий (боты и эксплойты)", 6, 18),
        f"CHART-{c_ts}": chart_node(c_ts, "Поминутная активность по серверам (MV)", 8, 42),
        f"CHART-{c_pie}": chart_node(c_pie, "Распределение игровых действий (MV)", 4, 42),
        f"CHART-{c_top}": chart_node(c_top, "Топ-15 игроков и аномалии (MV)", 12, 46),
    }


def ensure_dashboard(charts: dict[str, int], mv_ds_id: int) -> None:
    code, data = req("GET", "/dashboard/?q=(page_size:100)")
    for item in data.get("result", []):
        if item.get("slug") == DASHBOARD_SLUG:
            print(f"[provision] Дашборд '{DASHBOARD_TITLE}' уже существует (id={item['id']})")
            return

    native_filters = [
        {
            "id": "NATIVE_FILTER_SERVER",
            "name": "Сервер",
            "filterType": "filter_select",
            "targets": [{"datasetId": mv_ds_id, "column": {"name": "server_name"}}],
            "defaultDataMask": {
                "extraFormData": {},
                "filterState": {},
                "ownState": {},
            },
            "controlValues": {
                "enableEmptyFilter": False,
                "multiSelect": True,
                "searchAllOptions": False,
            },
            "cascadeParentIds": [],
            "scope": {"rootPath": ["ROOT_ID"], "excluded": []},
            "type": "NATIVE_FILTER",
        },
        {
            "id": "NATIVE_FILTER_TIME",
            "name": "Период времени",
            "filterType": "filter_time",
            "targets": [{}],
            "defaultDataMask": {
                "extraFormData": {},
                "filterState": {},
                "ownState": {},
            },
            "controlValues": {},
            "cascadeParentIds": [],
            "scope": {"rootPath": ["ROOT_ID"], "excluded": []},
            "type": "NATIVE_FILTER",
        },
    ]

    metadata = {
        "timed_refresh_immune_slices": [],
        "expanded_slices": {},
        "refresh_frequency": 10,
        "color_scheme": "supersetColors",
        "cross_filters_enabled": True,
        "native_filter_configuration": native_filters,
    }

    payload = {
        "dashboard_title": DASHBOARD_TITLE,
        "slug": DASHBOARD_SLUG,
        "published": True,
        "position_json": json.dumps(build_position(charts), ensure_ascii=False),
        "json_metadata": json.dumps(metadata, ensure_ascii=False),
    }

    code, data = req("POST", "/dashboard/", payload)
    if code not in (200, 201):
        sys.exit(f"[provision] Не удалось создать дашборд: {code} {data}")
    print(f"[provision] Создан дашборд '{DASHBOARD_TITLE}' (id={data.get('id')})")


def main() -> None:
    wait_for_superset()
    login()
    db_id = ensure_database()

    # Виртуальный датасет поверх Materialized View gameplay_minutely_agg
    mv_minutely_sql = f"""
        SELECT
            m.minute AS ts,
            s.server_name,
            s.region,
            m.action,
            countMerge(m.events_count) AS events_cnt,
            sumMerge(m.total_score) AS total_score,
            uniqMerge(m.unique_players) AS active_players,
            sumMerge(m.anomaly_count) AS anomalies_cnt
        FROM {CH_DB}.gameplay_minutely_agg AS m
        LEFT JOIN {CH_DB}.dim_game_servers AS s ON m.server_id = s.server_id
        GROUP BY ts, s.server_name, s.region, m.action
    """
    mv_ds = ensure_dataset(db_id, "mv_gameplay_minutely", mv_minutely_sql.strip())

    # Виртуальный датасет поверх Materialized View player_daily_leaderboard_agg
    mv_leaderboard_sql = f"""
        SELECT
            l.player_id,
            p.nickname,
            p.account_tier,
            maxMerge(l.max_level) AS max_level,
            sumMerge(l.total_score) AS total_score,
            maxMerge(l.max_single_score) AS max_single_score,
            countMerge(l.events_count) AS events_cnt,
            sumMerge(l.anomaly_count) AS anomalies_cnt
        FROM {CH_DB}.player_daily_leaderboard_agg AS l
        LEFT JOIN {CH_DB}.dim_players AS p ON l.player_id = p.player_id
        GROUP BY l.player_id, p.nickname, p.account_tier
        ORDER BY total_score DESC
        LIMIT 15
    """
    lb_ds = ensure_dataset(db_id, "mv_player_leaderboard", mv_leaderboard_sql.strip())

    charts: dict[str, int] = {}

    charts["Всего событий (MV)"] = ensure_chart(
        "Всего событий (MV)",
        "big_number_total",
        mv_ds,
        {
            "datasource": f"{mv_ds}__table",
            "viz_type": "big_number_total",
            "time_range": "No filter",
            "granularity_sqla": "ts",
            "metric": sql_metric("SUM(events_cnt)", "Всего событий"),
            "adhoc_filters": [],
            "y_axis_format": "SMART_NUMBER",
        },
    )

    charts["Аномалий (боты и эксплойты)"] = ensure_chart(
        "Аномалий (боты и эксплойты)",
        "big_number_total",
        mv_ds,
        {
            "datasource": f"{mv_ds}__table",
            "viz_type": "big_number_total",
            "time_range": "No filter",
            "granularity_sqla": "ts",
            "metric": sql_metric("SUM(anomalies_cnt)", "Аномалий"),
            "adhoc_filters": [],
            "y_axis_format": "SMART_NUMBER",
        },
    )

    charts["Поминутная активность по серверам (MV)"] = ensure_chart(
        "Поминутная активность по серверам (MV)",
        "echarts_timeseries_line",
        mv_ds,
        {
            "datasource": f"{mv_ds}__table",
            "viz_type": "echarts_timeseries_line",
            "time_range": "No filter",
            "granularity_sqla": "ts",
            "time_grain_sqla": "PT1H",
            "x_axis": "ts",
            "metrics": [sql_metric("SUM(events_cnt)", "Событий")],
            "groupby": ["server_name"],
            "adhoc_filters": [],
            "series_type": "line",
            "smooth": True,
            "show_legend": True,
            "color_scheme": "supersetColors",
            "row_limit": 10000,
        },
    )

    charts["Распределение игровых действий (MV)"] = ensure_chart(
        "Распределение игровых действий (MV)",
        "pie",
        mv_ds,
        {
            "datasource": f"{mv_ds}__table",
            "viz_type": "pie",
            "time_range": "No filter",
            "granularity_sqla": "ts",
            "groupby": ["action"],
            "metric": sql_metric("SUM(events_cnt)", "Событий"),
            "adhoc_filters": [],
            "show_legend": True,
            "label_type": "key_percent",
            "color_scheme": "supersetColors",
            "outerRadius": 70,
            "row_limit": 100,
        },
    )

    charts["Топ-15 игроков и аномалии (MV)"] = ensure_chart(
        "Топ-15 игроков и аномалии (MV)",
        "table",
        lb_ds,
        {
            "datasource": f"{lb_ds}__table",
            "viz_type": "table",
            "query_mode": "raw",
            "time_range": "No filter",
            "all_columns": [
                "player_id",
                "nickname",
                "account_tier",
                "max_level",
                "total_score",
                "max_single_score",
                "events_cnt",
                "anomalies_cnt",
            ],
            "metrics": [],
            "adhoc_filters": [],
            "row_limit": 15,
            "order_by_cols": [],
        },
    )

    ensure_dashboard(charts, mv_ds)
    print("[provision] Провижининг Superset успешно завершён.")


if __name__ == "__main__":
    main()
