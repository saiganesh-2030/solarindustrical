# Unified database helper supporting MySQL 8.0 primary with fast SQLite fallback.

import csv
import os
import sqlite3
from datetime import date, datetime
from decimal import Decimal
from config import ASSUMPTIONS, DATA_DIR, DB_PATH, MYSQL_CONFIG

try:
    import mysql.connector
    HAS_MYSQL = True
except ImportError:
    HAS_MYSQL = False

HISTORY_TABLES = {
    "weather_records",
    "solar_potential_records",
    "prediction_logs",
    "energy_analysis",
}

# Remember when MySQL is unreachable so fallback queries stay instant.
_mysql_unavailable = False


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


def _connect_mysql(use_db=True):
    if not HAS_MYSQL:
        raise RuntimeError("mysql-connector-python not installed")
    cfg = {
        "host": MYSQL_CONFIG["host"],
        "port": MYSQL_CONFIG["port"],
        "user": MYSQL_CONFIG["user"],
        "password": MYSQL_CONFIG["password"],
        "connection_timeout": MYSQL_CONFIG.get("connect_timeout", 2),
    }
    if use_db:
        cfg["database"] = MYSQL_CONFIG["database"]
    return mysql.connector.connect(**cfg)


def get_connection():
    # Connect to MySQL if available; otherwise fall back to local SQLite immediately.
    global _mysql_unavailable
    if HAS_MYSQL and not _mysql_unavailable:
        try:
            return _connect_mysql(use_db=True), "mysql"
        except Exception as err:
            if getattr(err, "errno", None) == 1049:
                try:
                    tmp = _connect_mysql(use_db=False)
                    cur = tmp.cursor()
                    cur.execute(f"CREATE DATABASE IF NOT EXISTS `{MYSQL_CONFIG['database']}`")
                    tmp.commit()
                    cur.close()
                    tmp.close()
                    return _connect_mysql(use_db=True), "mysql"
                except Exception as create_err:
                    _mysql_unavailable = True
                    print(f"[Database Notice] MySQL unavailable ({create_err}); using SQLite.")
            else:
                _mysql_unavailable = True
                print(f"[Database Notice] MySQL unavailable ({err}); using SQLite.")

    try:
        os.makedirs(os.path.dirname(DB_PATH), exist_ok=True)
        conn = sqlite3.connect(DB_PATH)
        conn.row_factory = sqlite3.Row
        return conn, "sqlite"
    except Exception as err:
        print(f"[Database Error] SQLite connection failed: {err}")
        return None, None


def get_active_backend():
    conn, engine = get_connection()
    if not conn:
        return "Unavailable"
    conn.close()
    return f"MySQL ({MYSQL_CONFIG['database']})" if engine == "mysql" else f"SQLite ({os.path.basename(DB_PATH)})"


def init_db():
    # Create required tables and seed CSV reference data when empty.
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

        table_ddls = [
            f"""CREATE TABLE IF NOT EXISTS weather_records (
                id {pk}, location {vchar} NOT NULL, state {vchar} NOT NULL,
                latitude {num} NOT NULL, longitude {num} NOT NULL,
                temperature {num} NOT NULL, humidity {num} NOT NULL,
                cloud_cover {num} NOT NULL, wind_speed {num} NOT NULL,
                precipitation {num} NOT NULL, solar_radiation {num} NOT NULL,
                source {vchar} NOT NULL, fetched_at DATETIME DEFAULT CURRENT_TIMESTAMP
            )""",
            f"""CREATE TABLE IF NOT EXISTS solar_potential_records (
                id {pk}, latitude {num} NOT NULL, longitude {num} NOT NULL,
                annual_psh {num} NOT NULL, monthly_json TEXT NOT NULL,
                source {vchar} NOT NULL, fetched_at DATETIME DEFAULT CURRENT_TIMESTAMP
            )""",
            f"""CREATE TABLE IF NOT EXISTS prediction_logs (
                id {pk}, endpoint {vchar} NOT NULL, latitude {num}, longitude {num},
                capacity_kw {num}, predicted_value {num} NOT NULL, details TEXT,
                created_at DATETIME DEFAULT CURRENT_TIMESTAMP
            )""",
            f"""CREATE TABLE IF NOT EXISTS energy_analysis (
                id {pk}, location {vchar} NOT NULL, state {vchar} NOT NULL,
                industry_type {vchar} NOT NULL, estimated_daily_demand_kwh {num} NOT NULL,
                recommended_capacity_kw {num} NOT NULL, annual_solar_generation_kwh {num} NOT NULL,
                grid_cost {num} NOT NULL, hybrid_cost {num} NOT NULL, solar_cost {num} NOT NULL,
                annual_savings {num} NOT NULL, installation_cost {num} NOT NULL,
                roi_percent {num} NOT NULL, payback_years {num} NOT NULL,
                recommendation {vchar} NOT NULL, confidence {vchar} NOT NULL,
                created_at DATETIME DEFAULT CURRENT_TIMESTAMP
            )""",
            f"""CREATE TABLE IF NOT EXISTS state_tariffs (
                id {pk}, state {vchar} NOT NULL UNIQUE, discom {vchar} NOT NULL,
                category {vchar} NOT NULL, energy_charge_per_kwh {num} NULL,
                fixed_charge_note TEXT, export_credit_per_kwh {num} NULL,
                source_name {vchar} NOT NULL, source_url {vchar} NOT NULL,
                effective_date {vchar} NOT NULL, verified BOOLEAN DEFAULT 0,
                notes TEXT, last_checked {vchar} NOT NULL
            )""",
            f"""CREATE TABLE IF NOT EXISTS cost_benchmarks (
                id {pk}, region {vchar} NOT NULL, cost_per_kw {num} NOT NULL,
                source_name {vchar} NOT NULL, source_url {vchar} NOT NULL,
                as_of_date {vchar} NOT NULL, notes TEXT
            )""",
            f"""CREATE TABLE IF NOT EXISTS industry_benchmarks (
                id {pk}, industry_type {vchar} NOT NULL UNIQUE, description TEXT NOT NULL,
                connected_load_kw {num} NOT NULL, hourly_profile_json TEXT NOT NULL,
                source_note TEXT NOT NULL
            )""",
        ]
        for ddl in table_ddls:
            cursor.execute(ddl)

        cursor.execute("SELECT COUNT(*) AS cnt FROM state_tariffs")
        if cursor.fetchone()["cnt"] == 0:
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

        cursor.execute("SELECT COUNT(*) AS cnt FROM cost_benchmarks")
        if cursor.fetchone()["cnt"] == 0:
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

        cursor.execute("SELECT COUNT(*) AS cnt FROM industry_benchmarks")
        if cursor.fetchone()["cnt"] == 0:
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

        conn.commit()
        cursor.close()
        conn.close()
        label = f"MySQL ({MYSQL_CONFIG['database']})" if is_mysql else f"SQLite ({os.path.basename(DB_PATH)})"
        print(f"[Database] Ready: {label}")
        return True
    except Exception as err:
        print(f"[Database Error] Initialization error: {err}")
        return False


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
        conn.close()
        return insert_id
    except Exception as err:
        print(f"[Database Error] Insert failed on {table_name}: {err}")
        return None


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
        conn.close()
        return result
    except Exception as err:
        print(f"[Database Error] Query failed: {err}")
        return None if single else []


def fetch_all(query, params=None):
    return _run_select(query, params, single=False)


def fetch_one(query, params=None):
    return _run_select(query, params, single=True)


def get_history_snapshot(limit=20):
    limit_n = max(1, min(int(limit), 100))
    return {
        "status": "success",
        "database_backend": get_active_backend(),
        "records": fetch_all(f"SELECT * FROM energy_analysis ORDER BY created_at DESC, id DESC LIMIT {limit_n}"),
        "weather_records": fetch_all(f"SELECT * FROM weather_records ORDER BY fetched_at DESC, id DESC LIMIT {limit_n}"),
        "solar_potential_records": fetch_all(
            f"SELECT id, latitude, longitude, annual_psh, source, fetched_at FROM solar_potential_records ORDER BY fetched_at DESC, id DESC LIMIT {limit_n}"
        ),
        "prediction_logs": fetch_all(f"SELECT * FROM prediction_logs ORDER BY created_at DESC, id DESC LIMIT {limit_n}"),
    }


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
        conn.close()
        return result
    except Exception as err:
        print(f"[Database Error] Delete failed on {table_name}: {err}")
        return False if row_id is not None else 0


def delete_history_row(table_name, row_id):
    return _run_delete(table_name, row_id=row_id)


def clear_history_table(table_name):
    return _run_delete(table_name)
