# Unified database helper supporting MySQL / TiDB Cloud connection pooling with local SQLite fallback.

import csv
import os
import sqlite3
import threading
import time
from datetime import date, datetime
from decimal import Decimal
from config import ASSUMPTIONS, DATA_DIR, DB_PATH, MYSQL_CONFIG

try:
    import mysql.connector
    from mysql.connector import errors as mysql_errors
    from mysql.connector import pooling
    HAS_MYSQL = True
except ImportError:
    HAS_MYSQL = False
    mysql_errors = None
    pooling = None

HISTORY_TABLES = {
    "weather_records",
    "solar_potential_records",
    "prediction_logs",
    "energy_analysis",
}

# Remember when local MySQL is unreachable so local fallback stays instant.
_mysql_unavailable = False
_mysql_pool = None
_pool_lock = threading.Lock()

_TABLE_DDLS = {
    "weather_records": """CREATE TABLE IF NOT EXISTS weather_records (
        id {pk}, location {vchar} NOT NULL, state {vchar} NOT NULL,
        latitude {num} NOT NULL, longitude {num} NOT NULL,
        temperature {num} NOT NULL, humidity {num} NOT NULL,
        cloud_cover {num} NOT NULL, wind_speed {num} NOT NULL,
        precipitation {num} NOT NULL, solar_radiation {num} NOT NULL,
        source {vchar} NOT NULL, fetched_at DATETIME DEFAULT CURRENT_TIMESTAMP
    )""",
    "solar_potential_records": """CREATE TABLE IF NOT EXISTS solar_potential_records (
        id {pk}, latitude {num} NOT NULL, longitude {num} NOT NULL,
        annual_psh {num} NOT NULL, monthly_json TEXT NOT NULL,
        source {vchar} NOT NULL, fetched_at DATETIME DEFAULT CURRENT_TIMESTAMP
    )""",
    "prediction_logs": """CREATE TABLE IF NOT EXISTS prediction_logs (
        id {pk}, endpoint {vchar} NOT NULL, latitude {num}, longitude {num},
        capacity_kw {num}, predicted_value {num} NOT NULL, details TEXT,
        created_at DATETIME DEFAULT CURRENT_TIMESTAMP
    )""",
    "energy_analysis": """CREATE TABLE IF NOT EXISTS energy_analysis (
        id {pk}, location {vchar} NOT NULL, state {vchar} NOT NULL,
        industry_type {vchar} NOT NULL, estimated_daily_demand_kwh {num} NOT NULL,
        recommended_capacity_kw {num} NOT NULL, annual_solar_generation_kwh {num} NOT NULL,
        grid_cost {num} NOT NULL, hybrid_cost {num} NOT NULL, solar_cost {num} NOT NULL,
        annual_savings {num} NOT NULL, installation_cost {num} NOT NULL,
        roi_percent {num} NOT NULL, payback_years {num} NOT NULL,
        recommendation {vchar} NOT NULL, confidence {vchar} NOT NULL,
        created_at DATETIME DEFAULT CURRENT_TIMESTAMP
    )""",
    "state_tariffs": """CREATE TABLE IF NOT EXISTS state_tariffs (
        id {pk}, state {vchar} NOT NULL UNIQUE, discom {vchar} NOT NULL,
        category {vchar} NOT NULL, energy_charge_per_kwh {num} NULL,
        fixed_charge_note TEXT, export_credit_per_kwh {num} NULL,
        source_name {vchar} NOT NULL, source_url {vchar} NOT NULL,
        effective_date {vchar} NOT NULL, verified BOOLEAN DEFAULT 0,
        notes TEXT, last_checked {vchar} NOT NULL
    )""",
    "cost_benchmarks": """CREATE TABLE IF NOT EXISTS cost_benchmarks (
        id {pk}, region {vchar} NOT NULL, cost_per_kw {num} NOT NULL,
        source_name {vchar} NOT NULL, source_url {vchar} NOT NULL,
        as_of_date {vchar} NOT NULL, notes TEXT
    )""",
    "industry_benchmarks": """CREATE TABLE IF NOT EXISTS industry_benchmarks (
        id {pk}, industry_type {vchar} NOT NULL UNIQUE, description TEXT NOT NULL,
        connected_load_kw {num} NOT NULL, hourly_profile_json TEXT NOT NULL,
        source_note TEXT NOT NULL
    )""",
}

_INDEX_SPECS = [
    ("idx_energy_analysis_created", "energy_analysis", "created_at, id"),
    ("idx_prediction_logs_created", "prediction_logs", "created_at, id"),
    ("idx_solar_potential_fetched", "solar_potential_records", "fetched_at, id"),
    ("idx_weather_fetched", "weather_records", "fetched_at, id"),
    ("idx_weather_state_fetched", "weather_records", "state, fetched_at"),
]


def _clean_row(row):
    # Convert Decimal and datetime values so rows serialize cleanly to JSON.
    clean = {}
    for k, v in dict(row).items():
        if isinstance(v, Decimal):
            clean[k] = float(v)
        elif isinstance(v, datetime):
            clean[k] = v.strftime("%Y-%m-%d %H:%M:%S")
        elif isinstance(v, date):
            clean[k] = v.isoformat()
        else:
            clean[k] = v
    return clean


def _backend_label(engine):
    if engine == "mysql":
        prefix = "MySQL / TiDB Cloud" if MYSQL_CONFIG.get("is_remote") else "MySQL"
        return f"{prefix} ({MYSQL_CONFIG['database']})"
    if engine == "sqlite":
        return f"SQLite ({os.path.basename(DB_PATH)})"
    return "Unavailable"


def _build_mysql_kwargs(use_db=True):
    cfg = {
        "host": MYSQL_CONFIG["host"],
        "port": MYSQL_CONFIG["port"],
        "user": MYSQL_CONFIG["user"],
        "password": MYSQL_CONFIG["password"],
        "connection_timeout": MYSQL_CONFIG.get("connect_timeout", 10),
    }
    if use_db:
        cfg["database"] = MYSQL_CONFIG["database"]
    if MYSQL_CONFIG.get("use_tls"):
        ssl_ca = MYSQL_CONFIG.get("ssl_ca")
        if not ssl_ca or not os.path.exists(ssl_ca):
            raise RuntimeError(
                "TLS is required for TiDB Cloud / remote MySQL, but no trusted CA bundle was found "
                "(set DB_SSL_CA or ensure certifi / system CA certificates are installed)."
            )
        cfg["ssl_ca"] = ssl_ca
        cfg["ssl_verify_cert"] = True
        cfg["ssl_verify_identity"] = True
    return cfg


def _get_mysql_pool():
    global _mysql_pool
    if _mysql_pool is None:
        with _pool_lock:
            if _mysql_pool is None:
                _mysql_pool = pooling.MySQLConnectionPool(
                    pool_name="solar_pool",
                    pool_size=MYSQL_CONFIG.get("pool_size", 8),
                    pool_reset_session=True,
                    **_build_mysql_kwargs(use_db=True),
                )
    return _mysql_pool


def _acquire_pooled_mysql():
    pool = _get_mysql_pool()
    for _ in range(20):
        try:
            conn = pool.get_connection()
            if not conn.is_connected():
                conn.reconnect(attempts=1, delay=0)
            return conn
        except mysql_errors.PoolError:
            time.sleep(0.05)
    # Last resort if pool stays temporarily saturated under heavy burst
    return mysql.connector.connect(**_build_mysql_kwargs(use_db=True))


def get_connection():
    # Get a pooled MySQL / TiDB Cloud connection; fall back to SQLite only for local development.
    global _mysql_unavailable, _mysql_pool
    is_remote = bool(MYSQL_CONFIG.get("is_remote"))

    if HAS_MYSQL and (is_remote or not _mysql_unavailable):
        try:
            return _acquire_pooled_mysql(), "mysql"
        except Exception as err:
            if getattr(err, "errno", None) == 1049:
                try:
                    tmp = mysql.connector.connect(**_build_mysql_kwargs(use_db=False))
                    cur = tmp.cursor()
                    cur.execute(f"CREATE DATABASE IF NOT EXISTS `{MYSQL_CONFIG['database']}`")
                    tmp.commit()
                    cur.close()
                    tmp.close()
                    with _pool_lock:
                        _mysql_pool = None
                    return _acquire_pooled_mysql(), "mysql"
                except Exception as create_err:
                    err = create_err

            if is_remote:
                print(
                    f"[Database Error] Remote TiDB/MySQL connection failed "
                    f"(host={MYSQL_CONFIG['host']}, port={MYSQL_CONFIG['port']}, "
                    f"database={MYSQL_CONFIG['database']}): {err}"
                )
                return None, None

            _mysql_unavailable = True
            print(f"[Database Notice] Local MySQL unavailable ({err}); using SQLite.")
    elif is_remote and not HAS_MYSQL:
        print("[Database Error] Remote TiDB/MySQL configured, but mysql-connector-python is not installed.")
        return None, None

    try:
        os.makedirs(os.path.dirname(DB_PATH), exist_ok=True)
        conn = sqlite3.connect(DB_PATH)
        conn.row_factory = sqlite3.Row
        return conn, "sqlite"
    except Exception as err:
        print(f"[Database Error] SQLite connection failed: {err}")
        return None, None


def init_db():
    # Create only missing tables/indexes and seed empty reference tables using minimal round-trips.
    conn, engine = get_connection()
    if conn is None:
        return False

    is_mysql = engine == "mysql"
    pk = "INT AUTO_INCREMENT PRIMARY KEY" if is_mysql else "INTEGER PRIMARY KEY AUTOINCREMENT"
    num = "DOUBLE" if is_mysql else "REAL"
    vchar = "VARCHAR(255)" if is_mysql else "TEXT"
    ph = "%s" if is_mysql else "?"
    ins_ignore = "INSERT IGNORE INTO" if is_mysql else "INSERT OR IGNORE INTO"

    try:
        cursor = conn.cursor(dictionary=True) if is_mysql else conn.cursor()

        # 1. Inspect existing tables in one query instead of running 7 blind DDLs
        if is_mysql:
            cursor.execute("SHOW TABLES")
            existing_tables = {list(r.values())[0] for r in cursor.fetchall()}
        else:
            cursor.execute("SELECT name FROM sqlite_schema WHERE type='table'")
            existing_tables = {r[0] for r in cursor.fetchall()}

        changed = False
        for tbl_name, ddl_tpl in _TABLE_DDLS.items():
            if tbl_name not in existing_tables:
                cursor.execute(ddl_tpl.format(pk=pk, num=num, vchar=vchar))
                changed = True

        # 2. Ensure query indexes exist without modifying or deleting existing records
        if is_mysql:
            cursor.execute(
                "SELECT DISTINCT INDEX_NAME FROM information_schema.STATISTICS WHERE TABLE_SCHEMA = %s",
                (MYSQL_CONFIG["database"],),
            )
            existing_indexes = {r["INDEX_NAME"] for r in cursor.fetchall()}
            for idx_name, tbl_name, cols in _INDEX_SPECS:
                if idx_name not in existing_indexes:
                    cursor.execute(f"CREATE INDEX {idx_name} ON {tbl_name} ({cols})")
                    changed = True
        else:
            cursor.execute("SELECT name FROM sqlite_schema WHERE type='index'")
            existing_indexes = {r[0] for r in cursor.fetchall()}
            for idx_name, tbl_name, cols in _INDEX_SPECS:
                if idx_name not in existing_indexes:
                    cursor.execute(f"CREATE INDEX IF NOT EXISTS {idx_name} ON {tbl_name} ({cols})")
                    changed = True

        # 3. Check all 3 reference table counts in a single query
        cursor.execute(
            "SELECT "
            "(SELECT COUNT(*) FROM state_tariffs) AS t_cnt, "
            "(SELECT COUNT(*) FROM cost_benchmarks) AS c_cnt, "
            "(SELECT COUNT(*) FROM industry_benchmarks) AS i_cnt"
        )
        counts = cursor.fetchone()

        if counts["t_cnt"] == 0:
            tariffs_csv = os.path.join(DATA_DIR, "state_tariffs.csv")
            if os.path.exists(tariffs_csv):
                with open(tariffs_csv, "r", encoding="utf-8") as f:
                    for r in csv.DictReader(f):
                        ec = float(r["energy_charge_per_kwh"]) if r.get("energy_charge_per_kwh") else None
                        xc = float(r["export_credit_per_kwh"]) if r.get("export_credit_per_kwh") else None
                        v = 1 if str(r.get("verified", "")).strip().lower() in {"true", "1"} else 0
                        cursor.execute(
                            f"""{ins_ignore} state_tariffs
                            (state, discom, category, energy_charge_per_kwh, fixed_charge_note, export_credit_per_kwh,
                             source_name, source_url, effective_date, verified, notes, last_checked)
                            VALUES ({', '.join([ph] * 12)})""",
                            (
                                r["state"], r["discom"], r["category"], ec, r.get("fixed_charge_note", ""), xc,
                                r.get("source_name", ""), r.get("source_url", ""), r.get("effective_date", ""),
                                v, r.get("notes", ""), r.get("last_checked", ""),
                            ),
                        )
                changed = True

        if counts["c_cnt"] == 0:
            cursor.execute(
                f"INSERT INTO cost_benchmarks (region, cost_per_kw, source_name, source_url, as_of_date, notes) VALUES ({', '.join([ph] * 6)})",
                (
                    "National Average (India)",
                    ASSUMPTIONS["default_cost_per_kw"],
                    "MNRE Benchmark Cost",
                    "https://mnre.gov.in",
                    "2024-01-01",
                    "Turnkey industrial rooftop solar benchmark.",
                ),
            )
            changed = True

        if counts["i_cnt"] == 0:
            ind_csv = os.path.join(DATA_DIR, "industry_benchmarks.csv")
            if os.path.exists(ind_csv):
                with open(ind_csv, "r", encoding="utf-8") as f:
                    for r in csv.DictReader(f):
                        cl = float(r["connected_load_kw"]) if r.get("connected_load_kw") else 100.0
                        cursor.execute(
                            f"""{ins_ignore} industry_benchmarks
                            (industry_type, description, connected_load_kw, hourly_profile_json, source_note)
                            VALUES ({', '.join([ph] * 5)})""",
                            (r["industry_type"], r["description"], cl, r["hourly_profile_json"], r["source_note"]),
                        )
                changed = True

        if changed:
            conn.commit()
        cursor.close()
        print(f"[Database] Ready: {_backend_label(engine)}")
        return True
    except Exception as err:
        print(f"[Database Error] Initialization error: {err}")
        return False
    finally:
        conn.close()


def insert_row(table_name, data_dict):
    conn, engine = get_connection()
    if conn is None:
        return None
    try:
        cursor = conn.cursor()
        cols = list(data_dict.keys())
        ph = "%s" if engine == "mysql" else "?"
        sql = f"INSERT INTO {table_name} ({', '.join(cols)}) VALUES ({', '.join([ph] * len(cols))})"
        cursor.execute(sql, [data_dict[c] for c in cols])
        insert_id = cursor.lastrowid
        conn.commit()
        cursor.close()
        return insert_id
    except Exception as err:
        print(f"[Database Error] Insert failed on {table_name}: {err}")
        return None
    finally:
        conn.close()


def _run_select(query, params=None, single=False):
    conn, engine = get_connection()
    if conn is None:
        return None if single else []
    try:
        cursor = conn.cursor(dictionary=True) if engine == "mysql" else conn.cursor()
        safe_query = query.replace("?", "%s") if engine == "mysql" else query.replace("%s", "?")
        cursor.execute(safe_query, params or ())
        if single:
            row = cursor.fetchone()
            result = _clean_row(row) if row else None
        else:
            result = [_clean_row(r) for r in cursor.fetchall()]
        cursor.close()
        return result
    except Exception as err:
        print(f"[Database Error] Query failed: {err}")
        return None if single else []
    finally:
        conn.close()


def fetch_all(query, params=None):
    return _run_select(query, params, single=False)


def fetch_one(query, params=None):
    return _run_select(query, params, single=True)


def get_history_snapshot(limit=20):
    # Fetch only the columns rendered on the dashboard using a single database connection.
    limit_n = max(1, min(int(limit), 100))
    conn, engine = get_connection()
    if conn is None:
        return {
            "status": "success",
            "database_backend": "Unavailable",
            "records": [],
            "weather_records": [],
            "solar_potential_records": [],
            "prediction_logs": [],
        }

    try:
        cursor = conn.cursor(dictionary=True) if engine == "mysql" else conn.cursor()

        def _fetch_rows(sql):
            cursor.execute(sql)
            return [_clean_row(r) for r in cursor.fetchall()]

        return {
            "status": "success",
            "database_backend": _backend_label(engine),
            "records": _fetch_rows(
                "SELECT id, location, state, industry_type, recommendation, "
                "recommended_capacity_kw, annual_savings, payback_years, created_at "
                f"FROM energy_analysis ORDER BY created_at DESC, id DESC LIMIT {limit_n}"
            ),
            "weather_records": _fetch_rows(
                "SELECT id, location, state, temperature, solar_radiation, cloud_cover, wind_speed, fetched_at "
                f"FROM weather_records ORDER BY fetched_at DESC, id DESC LIMIT {limit_n}"
            ),
            "solar_potential_records": _fetch_rows(
                "SELECT id, latitude, longitude, annual_psh, source, fetched_at "
                f"FROM solar_potential_records ORDER BY fetched_at DESC, id DESC LIMIT {limit_n}"
            ),
            "prediction_logs": _fetch_rows(
                "SELECT id, endpoint, capacity_kw, predicted_value, details, created_at "
                f"FROM prediction_logs ORDER BY created_at DESC, id DESC LIMIT {limit_n}"
            ),
        }
    except Exception as err:
        print(f"[Database Error] History snapshot failed: {err}")
        return {
            "status": "success",
            "database_backend": _backend_label(engine),
            "records": [],
            "weather_records": [],
            "solar_potential_records": [],
            "prediction_logs": [],
        }
    finally:
        conn.close()


def _run_delete(table_name, row_id=None):
    if table_name not in HISTORY_TABLES:
        raise ValueError(f"Unsupported table: {table_name}")
    conn, engine = get_connection()
    if conn is None:
        return False if row_id is not None else 0
    try:
        cursor = conn.cursor()
        if row_id is not None:
            ph = "%s" if engine == "mysql" else "?"
            cursor.execute(f"DELETE FROM {table_name} WHERE id = {ph}", (int(row_id),))
            result = cursor.rowcount > 0
        else:
            cursor.execute(f"DELETE FROM {table_name}")
            result = cursor.rowcount
        conn.commit()
        cursor.close()
        return result
    except Exception as err:
        print(f"[Database Error] Delete failed on {table_name}: {err}")
        return False if row_id is not None else 0
    finally:
        conn.close()


def delete_history_row(table_name, row_id):
    return _run_delete(table_name, row_id=row_id)


def clear_history_table(table_name):
    return _run_delete(table_name)
