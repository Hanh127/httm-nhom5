"""MySQL 8.0 database helper for Smart Parking (shared backend)."""

from __future__ import annotations

import os
from contextlib import contextmanager
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any, Iterator

import pymysql
from dotenv import load_dotenv
from pymysql.cursors import DictCursor

BASE_DIR = Path(__file__).parent
load_dotenv(BASE_DIR / ".env")

MYSQL_HOST = os.getenv("MYSQL_HOST", "127.0.0.1")
MYSQL_PORT = int(os.getenv("MYSQL_PORT", "3306"))
MYSQL_USER = os.getenv("MYSQL_USER", "root")
MYSQL_PASSWORD = os.getenv("MYSQL_PASSWORD", "")
MYSQL_DB = os.getenv("MYSQL_DB", "smart_parking")

TARIFF_VND_PER_HOUR = {
    "oto": 10000,
    "xe_tai": 15000,
}


def get_connection(use_db: bool = True) -> pymysql.connections.Connection:
    """Open a PyMySQL connection using DictCursor."""
    kwargs: dict[str, Any] = {
        "host": MYSQL_HOST,
        "port": MYSQL_PORT,
        "user": MYSQL_USER,
        "password": MYSQL_PASSWORD,
        "charset": "utf8mb4",
        "cursorclass": DictCursor,
        "autocommit": False,
    }
    if use_db:
        kwargs["database"] = MYSQL_DB
    return pymysql.connect(**kwargs)


@contextmanager
def db_session() -> Iterator[pymysql.connections.Connection]:
    """Context manager that commits on success and rolls back on exception."""
    conn = get_connection(use_db=True)
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def query_all(conn: pymysql.connections.Connection, sql: str, params: tuple[Any, ...] = ()) -> list[dict[str, Any]]:
    with conn.cursor() as cur:
        cur.execute(sql, params)
        return list(cur.fetchall())


def query_one(conn: pymysql.connections.Connection, sql: str, params: tuple[Any, ...] = ()) -> dict[str, Any] | None:
    with conn.cursor() as cur:
        cur.execute(sql, params)
        return cur.fetchone()


def execute_sql(conn: pymysql.connections.Connection, sql: str, params: tuple[Any, ...] = ()) -> int:
    with conn.cursor() as cur:
        cur.execute(sql, params)
        return cur.lastrowid


def init_db() -> None:
    """Create database, 6 tables from schema.sql, and seed sample data if empty."""
    schema_sql = (BASE_DIR / "schema.sql").read_text(encoding="utf-8")
    statements = [s.strip() for s in schema_sql.split(";") if s.strip()]

    conn = get_connection(use_db=False)
    try:
        with conn.cursor() as cur:
            for stmt in statements:
                cur.execute(stmt)
        conn.commit()
    finally:
        conn.close()

    with db_session() as conn:
        member_columns = query_all(conn, "SHOW COLUMNS FROM members")
        member_column_names = {str(column["Field"]) for column in member_columns}
        if "password_hash" not in member_column_names:
            execute_sql(conn, "ALTER TABLE members ADD COLUMN password_hash VARCHAR(64) NULL AFTER balance")
        execute_sql(conn, "UPDATE members SET password_hash = SHA2('123456', 256) WHERE password_hash IS NULL OR password_hash = ''")
        execute_sql(conn, "ALTER TABLE members MODIFY password_hash VARCHAR(64) NOT NULL")

        # Repair databases created by an older schema that did not define
        # created_at / time_in defaults. CREATE TABLE IF NOT EXISTS cannot update them.
        execute_sql(
            conn,
            "ALTER TABLE transactions MODIFY created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP",
        )
        execute_sql(
            conn,
            "ALTER TABLE system_logs MODIFY created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP",
        )
        execute_sql(
            conn,
            "ALTER TABLE parking_sessions MODIFY time_in DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP",
        )
        execute_sql(
            conn,
            "ALTER TABLE members MODIFY created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP",
        )
        if not query_one(conn, "SHOW COLUMNS FROM parking_sessions LIKE 'entry_token'"):
            execute_sql(conn, """
                ALTER TABLE parking_sessions
                  MODIFY status ENUM('parked', 'awaiting_cash', 'completed', 'alert_mismatch',
                                     'entry_pending', 'entry_cancelled') NOT NULL DEFAULT 'parked',
                  ADD COLUMN entry_token CHAR(36) NULL UNIQUE
            """)

        if not query_one(conn, "SHOW COLUMNS FROM parking_sessions LIKE 'exit_token'"):
            execute_sql(conn, "ALTER TABLE parking_sessions ADD COLUMN exit_token CHAR(36) NULL UNIQUE")

        if not query_one(conn, "SHOW COLUMNS FROM transactions LIKE 'topup_request_id'"):
            execute_sql(
                conn,
                """
                ALTER TABLE transactions
                  ADD COLUMN topup_request_id CHAR(36) NULL,
                  ADD COLUMN topup_method ENUM('bank_transfer', 'momo', 'credit_card') NULL,
                  ADD UNIQUE KEY uq_tx_topup_request (student_id, topup_request_id)
                """,
            )

        slot_count = (query_one(conn, "SELECT COUNT(*) AS cnt FROM parking_slots") or {}).get("cnt", 0)
        if slot_count == 0:
            for sid in range(1, 5):
                status = "occupied" if sid == 1 else "empty"
                dist = 8.4 if sid == 1 else 45.0
                execute_sql(
                    conn,
                    "INSERT INTO parking_slots (slot_id, status, distance_cm) VALUES (%s, %s, %s)",
                    (sid, status, dist),
                )

        card_count = (query_one(conn, "SELECT COUNT(*) AS cnt FROM cards") or {}).get("cnt", 0)
        if card_count == 0:
            seed_cards = [
                ("MEM-60D4-001", "member", "Thẻ SV Nguyễn Văn An", 0, 1),
                ("MEM-51H9-002", "member", "Thẻ GV Trần Minh Khôi", 0, 0),
                ("GUEST-001", "guest", "Thẻ Vãng Lai 01", 0, 0),
                ("GUEST-002", "guest", "Thẻ Vãng Lai 02", 0, 0),
            ]
            for uid, ctype, label, locked, in_use in seed_cards:
                execute_sql(
                    conn,
                    "INSERT INTO cards (rfid_uid, card_type, label, is_locked, in_use) VALUES (%s, %s, %s, %s, %s)",
                    (uid, ctype, label, locked, in_use),
                )

            execute_sql(
                conn,
                """
                INSERT INTO members (student_id, full_name, role, rfid_uid, registered_plate, vehicle_type, balance, password_hash)
                VALUES
                  ('24050094', 'Nguyễn Văn An', 'student', 'MEM-60D4-001', '60D4-11418', 'oto', 150000, SHA2('123456', 256)),
                  ('24050127', 'Trần Minh Khôi', 'lecturer', 'MEM-51H9-002', '51H-988.21', 'oto', 320000, SHA2('123456', 256))
                """,
            )

            now = datetime.now()
            # 2 completed sessions + 1 currently parked session
            s1_in = (now - timedelta(hours=3, minutes=15)).strftime("%Y-%m-%d %H:%M:%S")
            s1_out = (now - timedelta(hours=1, minutes=40)).strftime("%Y-%m-%d %H:%M:%S")
            s2_in = (now - timedelta(hours=2, minutes=10)).strftime("%Y-%m-%d %H:%M:%S")
            s2_out = (now - timedelta(minutes=35)).strftime("%Y-%m-%d %H:%M:%S")
            s3_in = (now - timedelta(minutes=25)).strftime("%Y-%m-%d %H:%M:%S")

            execute_sql(
                conn,
                """
                INSERT INTO parking_sessions
                  (rfid_uid, slot_id, card_type, vehicle_type, plate_in, plate_out, time_in, time_out, fee, payment_method, status)
                VALUES
                  ('MEM-51H9-002', 2, 'member', 'oto', '51H-988.21', '51H-988.21', %s, %s, 20000, 'wallet', 'completed'),
                  ('GUEST-001', 3, 'guest', 'xe_tai', '61C-452.10', '61C-452.10', %s, %s, 30000, 'cash', 'completed'),
                  ('MEM-60D4-001', 1, 'member', 'oto', '60D4-11418', NULL, %s, NULL, 0, 'none', 'parked')
                """,
                (s1_in, s1_out, s2_in, s2_out, s3_in),
            )

            execute_sql(
                conn,
                """
                INSERT INTO transactions (student_id, rfid_uid, tx_type, amount, description, created_at)
                VALUES
                  ('24050127', 'MEM-51H9-002', 'parking_fee_wallet', -20000, 'Thu phí đỗ xe 51H-988.21 (2 giờ)', NOW()),
                  (NULL, 'GUEST-001', 'parking_fee_cash', 30000, 'Thu tiền mặt vãng lai 61C-452.10 (2 giờ)', NOW())
                """,
            )

            execute_sql(
                conn,
                """
                INSERT INTO system_logs (source, level, message)
                VALUES
                  ('GATE_IN', 'info', 'Xe thành viên 60D4-11418 vào bãi (Thẻ MEM-60D4-001)'),
                  ('GATE_OUT', 'info', 'Xe vãng lai 61C-452.10 ra bãi - Đã thu 30.000đ tiền mặt')
                """,
            )
