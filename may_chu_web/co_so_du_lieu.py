"""SQLite database schema, helpers, and initial seed data for Smart Parking."""

from __future__ import annotations

import os
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timedelta
from pathlib import Path
from typing import Iterator

DB_PATH = Path(os.getenv("PARKING_DB_PATH", Path(__file__).parent / "smart_parking.db"))

# Pricing in VND per hour (minimum 1 hour block)
TARIFF_VND_PER_HOUR = {
    "oto": 10000,
    "xe_tai": 15000,
}


def get_connection() -> sqlite3.Connection:
    conn = sqlite3.connect(DB_PATH, timeout=15.0, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode = WAL;")
    conn.execute("PRAGMA foreign_keys = ON;")
    return conn


@contextmanager
def db_session() -> Iterator[sqlite3.Connection]:
    conn = get_connection()
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def init_db() -> None:
    """Create tables if they do not exist and seed initial demo data once."""
    with db_session() as conn:
        conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS members (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                student_id TEXT UNIQUE NOT NULL,
                full_name TEXT NOT NULL,
                role TEXT NOT NULL DEFAULT 'Sinh viên',
                rfid_uid TEXT UNIQUE NOT NULL,
                registered_plate TEXT NOT NULL,
                vehicle_type TEXT NOT NULL DEFAULT 'oto',
                balance INTEGER NOT NULL DEFAULT 0,
                is_locked INTEGER NOT NULL DEFAULT 0,
                created_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS cards (
                rfid_uid TEXT PRIMARY KEY,
                card_type TEXT NOT NULL CHECK (card_type IN ('member', 'guest')),
                label TEXT NOT NULL,
                is_locked INTEGER NOT NULL DEFAULT 0,
                in_use INTEGER NOT NULL DEFAULT 0
            );

            CREATE TABLE IF NOT EXISTS parking_slots (
                slot_id INTEGER PRIMARY KEY,
                status TEXT NOT NULL DEFAULT 'empty' CHECK (status IN ('empty', 'occupied', 'misaligned', 'error')),
                distance_cm REAL DEFAULT 0.0,
                updated_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS parking_sessions (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                rfid_uid TEXT NOT NULL,
                card_type TEXT NOT NULL,
                vehicle_type TEXT NOT NULL DEFAULT 'oto',
                plate_in TEXT NOT NULL,
                plate_out TEXT,
                image_in TEXT,
                image_out TEXT,
                time_in TEXT NOT NULL,
                time_out TEXT,
                fee INTEGER NOT NULL DEFAULT 0,
                payment_method TEXT,
                status TEXT NOT NULL DEFAULT 'parked' CHECK (status IN ('parked', 'awaiting_cash', 'completed', 'alert_mismatch'))
            );

            CREATE TABLE IF NOT EXISTS transactions (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                student_id TEXT,
                rfid_uid TEXT NOT NULL,
                tx_type TEXT NOT NULL CHECK (tx_type IN ('topup', 'parking_fee_wallet', 'parking_fee_cash')),
                amount INTEGER NOT NULL,
                description TEXT NOT NULL,
                created_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS system_logs (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                level TEXT NOT NULL DEFAULT 'info',
                source TEXT NOT NULL,
                message TEXT NOT NULL,
                created_at TEXT NOT NULL
            );
            """
        )

        now = datetime.now()
        now_iso = now.isoformat(timespec="seconds")

        # Seed 4 parking slots (all empty by default when no car is present)
        if conn.execute("SELECT COUNT(*) FROM parking_slots").fetchone()[0] == 0:
            for slot_id in range(1, 5):
                conn.execute(
                    "INSERT INTO parking_slots (slot_id, status, distance_cm, updated_at) VALUES (?, 'empty', 46.0, ?)",
                    (slot_id, now_iso),
                )

        # Seed members + cards
        if conn.execute("SELECT COUNT(*) FROM members").fetchone()[0] == 0:
            seed_members = [
                ("24050094", "Nguyễn Thị Yến Thơ", "Sinh viên", "MEM-60D4-001", "60D4-11418", "oto", 150000),
                ("24050127", "Danh Thị Hồng Hạnh", "Sinh viên", "MEM-62B9-002", "62B9-99296", "oto", 200000),
                ("24050129", "Lê Quốc Thắng", "Giảng viên", "MEM-60G3-003", "60G3-43187", "xe_tai", 300000),
            ]
            for sid, name, role, uid, plate, vtype, bal in seed_members:
                conn.execute(
                    """
                    INSERT INTO members (student_id, full_name, role, rfid_uid, registered_plate, vehicle_type, balance, is_locked, created_at)
                    VALUES (?, ?, ?, ?, ?, ?, ?, 0, ?)
                    """,
                    (sid, name, role, uid, plate, vtype, bal, now_iso),
                )
                conn.execute(
                    "INSERT OR IGNORE INTO cards (rfid_uid, card_type, label, is_locked, in_use) VALUES (?, 'member', ?, 0, 0)",
                    (uid, f"Thẻ TV - {name}"),
                )

            seed_guests = [
                ("GUEST-001", "Thẻ Vãng Lai #1"),
                ("GUEST-002", "Thẻ Vãng Lai #2"),
                ("GUEST-003", "Thẻ Vãng Lai #3"),
            ]
            for uid, label in seed_guests:
                conn.execute(
                    "INSERT OR IGNORE INTO cards (rfid_uid, card_type, label, is_locked, in_use) VALUES (?, 'guest', ?, 0, 0)",
                    (uid, label),
                )

        # Seed 2 sample completed sessions so dashboard stats are non-empty on first run
        if conn.execute("SELECT COUNT(*) FROM parking_sessions").fetchone()[0] == 0:
            t1_in = (now - timedelta(hours=3, minutes=15)).isoformat(timespec="seconds")
            t1_out = (now - timedelta(hours=1, minutes=5)).isoformat(timespec="seconds")
            t2_in = (now - timedelta(hours=2, minutes=20)).isoformat(timespec="seconds")
            t2_out = (now - timedelta(minutes=35)).isoformat(timespec="seconds")
            conn.execute(
                """
                INSERT INTO parking_sessions (rfid_uid, card_type, vehicle_type, plate_in, plate_out, time_in, time_out, fee, payment_method, status)
                VALUES
                    ('MEM-60D4-001', 'member', 'oto', '60D4-11418', '60D4-11418', ?, ?, 30000, 'wallet', 'completed'),
                    ('GUEST-001', 'guest', 'xe_tai', '62H3-23879', '62H3-23879', ?, ?, 30000, 'cash', 'completed')
                """,
                (t1_in, t1_out, t2_in, t2_out),
            )
            conn.execute(
                """
                INSERT INTO transactions (student_id, rfid_uid, tx_type, amount, description, created_at)
                VALUES
                    ('24050094', 'MEM-60D4-001', 'parking_fee_wallet', -30000, 'Phí đỗ Ô tô (60D4-11418)', ?),
                    (NULL, 'GUEST-001', 'parking_fee_cash', 30000, 'Thu tiền mặt Xe tải (62H3-23879)', ?)
                """,
                (t1_out, t2_out),
            )
