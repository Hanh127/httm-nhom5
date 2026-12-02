"""MySQL 8.0 database schema (with real Foreign Keys), helpers, and initial seed data."""

from __future__ import annotations

import os
from contextlib import contextmanager
from datetime import datetime, timedelta
from typing import Any, Iterator

import pymysql
from pymysql.cursors import DictCursor

MYSQL_HOST = os.getenv("MYSQL_HOST", "localhost")
MYSQL_PORT = int(os.getenv("MYSQL_PORT", "3306"))
MYSQL_USER = os.getenv("MYSQL_USER", "root")
MYSQL_PASSWORD = os.getenv("MYSQL_PASSWORD", "123456")
MYSQL_DB = os.getenv("MYSQL_DB", "smart_parking")

TARIFF_VND_PER_HOUR = {
    "oto": 10000,
    "xe_tai": 15000,
}


def get_connection(use_db: bool = True) -> pymysql.connections.Connection:
    return pymysql.connect(
        host=MYSQL_HOST,
        port=MYSQL_PORT,
        user=MYSQL_USER,
        password=MYSQL_PASSWORD,
        database=MYSQL_DB if use_db else None,
        charset="utf8mb4",
        cursorclass=DictCursor,
        autocommit=False,
    )


@contextmanager
def db_session() -> Iterator[pymysql.connections.Connection]:
    conn = get_connection(use_db=True)
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def query_one(conn: pymysql.connections.Connection, sql: str, params: tuple = ()) -> dict[str, Any] | None:
    with conn.cursor() as cur:
        cur.execute(sql, params)
        return cur.fetchone()


def query_all(conn: pymysql.connections.Connection, sql: str, params: tuple = ()) -> list[dict[str, Any]]:
    with conn.cursor() as cur:
        cur.execute(sql, params)
        return list(cur.fetchall())


def execute_sql(conn: pymysql.connections.Connection, sql: str, params: tuple = ()) -> int:
    with conn.cursor() as cur:
        cur.execute(sql, params)
        return cur.lastrowid


def init_db() -> None:
    """Create MySQL database/tables with Foreign Keys if missing and seed demo data once."""
    root_conn = get_connection(use_db=False)
    try:
        with root_conn.cursor() as cur:
            cur.execute(
                f"CREATE DATABASE IF NOT EXISTS `{MYSQL_DB}` CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci"
            )
        root_conn.commit()
    finally:
        root_conn.close()

    with db_session() as conn:
        ddl_statements = [
            """
            CREATE TABLE IF NOT EXISTS cards (
                rfid_uid VARCHAR(64) PRIMARY KEY,
                card_type ENUM('member', 'guest') NOT NULL,
                label VARCHAR(120) NOT NULL,
                is_locked TINYINT(1) NOT NULL DEFAULT 0,
                in_use TINYINT(1) NOT NULL DEFAULT 0
            ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4
            """,
            """
            CREATE TABLE IF NOT EXISTS members (
                id INT AUTO_INCREMENT PRIMARY KEY,
                student_id VARCHAR(32) UNIQUE NOT NULL,
                full_name VARCHAR(120) NOT NULL,
                role VARCHAR(64) NOT NULL DEFAULT 'Sinh viên',
                rfid_uid VARCHAR(64) UNIQUE NOT NULL,
                registered_plate VARCHAR(32) NOT NULL,
                vehicle_type VARCHAR(16) NOT NULL DEFAULT 'oto',
                balance INT NOT NULL DEFAULT 0,
                is_locked TINYINT(1) NOT NULL DEFAULT 0,
                created_at VARCHAR(32) NOT NULL,
                CONSTRAINT fk_members_card FOREIGN KEY (rfid_uid) REFERENCES cards(rfid_uid) ON UPDATE CASCADE
            ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4
            """,
            """
            CREATE TABLE IF NOT EXISTS parking_slots (
                slot_id INT PRIMARY KEY,
                status ENUM('empty', 'occupied', 'misaligned', 'error') NOT NULL DEFAULT 'empty',
                distance_cm DOUBLE DEFAULT 0.0,
                updated_at VARCHAR(32) NOT NULL
            ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4
            """,
            """
            CREATE TABLE IF NOT EXISTS parking_sessions (
                id INT AUTO_INCREMENT PRIMARY KEY,
                rfid_uid VARCHAR(64) NOT NULL,
                slot_id INT NULL,
                card_type VARCHAR(16) NOT NULL,
                vehicle_type VARCHAR(16) NOT NULL DEFAULT 'oto',
                plate_in VARCHAR(32) NOT NULL,
                plate_out VARCHAR(32) NULL,
                image_in VARCHAR(255) NULL,
                image_out VARCHAR(255) NULL,
                time_in VARCHAR(32) NOT NULL,
                time_out VARCHAR(32) NULL,
                fee INT NOT NULL DEFAULT 0,
                payment_method VARCHAR(32) NULL,
                status ENUM('parked', 'awaiting_cash', 'completed', 'alert_mismatch') NOT NULL DEFAULT 'parked',
                CONSTRAINT fk_sessions_card FOREIGN KEY (rfid_uid) REFERENCES cards(rfid_uid) ON UPDATE CASCADE,
                CONSTRAINT fk_sessions_slot FOREIGN KEY (slot_id) REFERENCES parking_slots(slot_id) ON UPDATE CASCADE
            ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4
            """,
            """
            CREATE TABLE IF NOT EXISTS transactions (
                id INT AUTO_INCREMENT PRIMARY KEY,
                student_id VARCHAR(32) NULL,
                rfid_uid VARCHAR(64) NOT NULL,
                tx_type ENUM('topup', 'parking_fee_wallet', 'parking_fee_cash') NOT NULL,
                amount INT NOT NULL,
                description VARCHAR(255) NOT NULL,
                created_at VARCHAR(32) NOT NULL,
                CONSTRAINT fk_tx_member FOREIGN KEY (student_id) REFERENCES members(student_id) ON UPDATE CASCADE,
                CONSTRAINT fk_tx_card FOREIGN KEY (rfid_uid) REFERENCES cards(rfid_uid) ON UPDATE CASCADE
            ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4
            """,
            """
            CREATE TABLE IF NOT EXISTS system_logs (
                id INT AUTO_INCREMENT PRIMARY KEY,
                session_id INT NULL,
                level VARCHAR(16) NOT NULL DEFAULT 'info',
                source VARCHAR(32) NOT NULL,
                message VARCHAR(255) NOT NULL,
                created_at VARCHAR(32) NOT NULL,
                CONSTRAINT fk_logs_session FOREIGN KEY (session_id) REFERENCES parking_sessions(id) ON DELETE SET NULL
            ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4
            """,
        ]
        for ddl in ddl_statements:
            execute_sql(conn, ddl)

        now = datetime.now()
        now_iso = now.isoformat(timespec="seconds")

        if query_one(conn, "SELECT COUNT(*) AS cnt FROM parking_slots")["cnt"] == 0:
            for slot_id in range(1, 5):
                execute_sql(
                    conn,
                    "INSERT INTO parking_slots (slot_id, status, distance_cm, updated_at) VALUES (%s, 'empty', 46.0, %s)",
                    (slot_id, now_iso),
                )

        if query_one(conn, "SELECT COUNT(*) AS cnt FROM members")["cnt"] == 0:
            seed_members = [
                ("24050094", "Nguyễn Thị Yến Thơ", "Sinh viên", "MEM-60D4-001", "60D4-11418", "oto", 150000),
                ("24050127", "Danh Thị Hồng Hạnh", "Sinh viên", "MEM-62B9-002", "62B9-99296", "oto", 200000),
                ("24050129", "Lê Quốc Thắng", "Giảng viên", "MEM-60G3-003", "60G3-43187", "xe_tai", 300000),
            ]
            # Insert cards first to satisfy Foreign Key fk_members_card
            for _, name, _, uid, _, _, _ in seed_members:
                execute_sql(
                    conn,
                    "INSERT IGNORE INTO cards (rfid_uid, card_type, label, is_locked, in_use) VALUES (%s, 'member', %s, 0, 0)",
                    (uid, f"Thẻ TV - {name}"),
                )
            for uid, label in [("GUEST-001", "Thẻ Vãng Lai #1"), ("GUEST-002", "Thẻ Vãng Lai #2"), ("GUEST-003", "Thẻ Vãng Lai #3")]:
                execute_sql(
                    conn,
                    "INSERT IGNORE INTO cards (rfid_uid, card_type, label, is_locked, in_use) VALUES (%s, 'guest', %s, 0, 0)",
                    (uid, label),
                )
            for sid, name, role, uid, plate, vtype, bal in seed_members:
                execute_sql(
                    conn,
                    """
                    INSERT INTO members (student_id, full_name, role, rfid_uid, registered_plate, vehicle_type, balance, is_locked, created_at)
                    VALUES (%s, %s, %s, %s, %s, %s, %s, 0, %s)
                    """,
                    (sid, name, role, uid, plate, vtype, bal, now_iso),
                )

        if query_one(conn, "SELECT COUNT(*) AS cnt FROM parking_sessions")["cnt"] == 0:
            t1_in = (now - timedelta(hours=3, minutes=15)).isoformat(timespec="seconds")
            t1_out = (now - timedelta(hours=1, minutes=5)).isoformat(timespec="seconds")
            t2_in = (now - timedelta(hours=2, minutes=20)).isoformat(timespec="seconds")
            t2_out = (now - timedelta(minutes=35)).isoformat(timespec="seconds")
            execute_sql(
                conn,
                """
                INSERT INTO parking_sessions (rfid_uid, slot_id, card_type, vehicle_type, plate_in, plate_out, time_in, time_out, fee, payment_method, status)
                VALUES
                    ('MEM-60D4-001', 1, 'member', 'oto', '60D4-11418', '60D4-11418', %s, %s, 30000, 'wallet', 'completed'),
                    ('GUEST-001', 2, 'guest', 'xe_tai', '62H3-23879', '62H3-23879', %s, %s, 30000, 'cash', 'completed')
                """,
                (t1_in, t1_out, t2_in, t2_out),
            )
            execute_sql(
                conn,
                """
                INSERT INTO transactions (student_id, rfid_uid, tx_type, amount, description, created_at)
                VALUES
                    ('24050094', 'MEM-60D4-001', 'parking_fee_wallet', -30000, 'Phí đỗ Ô tô (60D4-11418)', %s),
                    (NULL, 'GUEST-001', 'parking_fee_cash', 30000, 'Thu tiền mặt Xe tải (62H3-23879)', %s)
                """,
                (t1_out, t2_out),
            )
