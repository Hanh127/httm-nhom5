"""Shared FastAPI Backend (MySQL 8.0) serving HMI and Admin Monitoring Dashboard."""

from __future__ import annotations

import math
import sys
from contextlib import asynccontextmanager
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any, Literal, Optional
from uuid import uuid4

from fastapi import FastAPI, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, RedirectResponse
from pydantic import UUID4, BaseModel, Field

from database import TARIFF_VND_PER_HOUR, db_session, execute_sql, init_db, query_all, query_one

ROOT_DIR = Path(__file__).resolve().parent.parent
QUAN_TRI_DIR = ROOT_DIR / "quan_tri"
HMI_DIR = ROOT_DIR / "hmi"


@asynccontextmanager
async def lifespan(_app: FastAPI):
    init_db()
    yield


app = FastAPI(title="Smart Parking Nhóm 5 - Shared Backend (MySQL)", lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)


def _serialize_dt(val: Any) -> str | None:
    if val is None:
        return None
    if isinstance(val, datetime):
        return val.strftime("%Y-%m-%d %H:%M:%S")
    return str(val)


def _serialize_rows(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    for row in rows:
        for k, v in list(row.items()):
            if isinstance(v, datetime):
                row[k] = _serialize_dt(v)
    return rows


# ==================== STATIC PORTALS ====================


@app.get("/")
def root_redirect():
    return RedirectResponse(url="/quan-tri")


@app.get("/quan-tri")
def serve_admin_dashboard():
    return FileResponse(QUAN_TRI_DIR / "index.html")


@app.get("/hmi")
def serve_hmi_page():
    return FileResponse(HMI_DIR / "hmi_servo.html")


@app.get("/api/health")
def health_check() -> dict[str, Any]:
    with db_session() as conn:
        row = query_one(conn, "SELECT 1 AS ok")
    return {"status": "ok", "mysql": bool(row and row.get("ok") == 1)}


# ==================== ADMIN MONITORING API (READ-ONLY) ====================


@app.get("/api/admin/overview")
def admin_overview() -> dict[str, Any]:
    with db_session() as conn:
        slots = _serialize_rows(
            query_all(
                conn,
                "SELECT slot_id, CONCAT('Ô ', slot_id) AS slot_name, status, distance_cm, updated_at FROM parking_slots ORDER BY slot_id",
            )
        )
        empty_slots = sum(1 for s in slots if s["status"] == "empty")
        occupied_slots = sum(1 for s in slots if s["status"] == "occupied")

        parked_row = query_one(
            conn,
            "SELECT COUNT(*) AS cnt FROM parking_sessions WHERE status IN ('parked', 'awaiting_cash')",
        )
        today_in_row = query_one(
            conn,
            "SELECT COUNT(*) AS cnt FROM parking_sessions WHERE DATE(time_in) = CURDATE()",
        )
        today_out_row = query_one(
            conn,
            "SELECT COUNT(*) AS cnt FROM parking_sessions WHERE time_out IS NOT NULL AND DATE(time_out) = CURDATE()",
        )
        today_rev_row = query_one(
            conn,
            """
            SELECT COALESCE(SUM(fee), 0) AS total
            FROM parking_sessions
            WHERE status = 'completed' AND time_out IS NOT NULL AND DATE(time_out) = CURDATE()
            """,
        )
        total_rev_row = query_one(
            conn,
            "SELECT COALESCE(SUM(fee), 0) AS total FROM parking_sessions WHERE status = 'completed'",
        )
        month_rev_row = query_one(
            conn,
            """
            SELECT COALESCE(SUM(fee), 0) AS total
            FROM parking_sessions
            WHERE status = 'completed' AND time_out IS NOT NULL
              AND YEAR(time_out) = YEAR(CURDATE()) AND MONTH(time_out) = MONTH(CURDATE())
            """,
        )
        completed_cnt_row = query_one(
            conn,
            "SELECT COUNT(*) AS cnt, COALESCE(AVG(fee), 0) AS avg_fee FROM parking_sessions WHERE status = 'completed'",
        )
        alert_row = query_one(
            conn,
            "SELECT COUNT(*) AS cnt FROM parking_sessions WHERE status = 'alert_mismatch'",
        )
        by_type = query_all(
            conn,
            """
            SELECT vehicle_type, COUNT(*) AS cnt, COALESCE(SUM(fee), 0) AS revenue
            FROM parking_sessions
            GROUP BY vehicle_type
            """,
        )
        by_payment = query_all(
            conn,
            """
            SELECT payment_method, COUNT(*) AS cnt, COALESCE(SUM(fee), 0) AS revenue
            FROM parking_sessions
            WHERE status = 'completed'
            GROUP BY payment_method
            """,
        )
        report_date = query_one(conn, "SELECT CURDATE() AS today")["today"]
        first_revenue_day = report_date - timedelta(days=59)
        first_traffic_day = report_date - timedelta(days=29)
        next_day = report_date + timedelta(days=1)
        daily_revenue_rows = query_all(
            conn,
            """
            SELECT DATE(time_out) AS day_date,
                   COUNT(*) AS turns,
                   COALESCE(SUM(fee), 0) AS revenue,
                   SUM(CASE WHEN payment_method = 'wallet' THEN fee ELSE 0 END) AS wallet,
                   SUM(CASE WHEN payment_method = 'cash' THEN fee ELSE 0 END) AS cash
            FROM parking_sessions
            WHERE status = 'completed' AND time_out >= %s AND time_out < %s
            GROUP BY DATE(time_out)
            """,
            (first_revenue_day, next_day),
        )
        for row in by_type:
            row["revenue"] = int(row.get("revenue", 0) or 0)
        for row in by_payment:
            row["revenue"] = int(row.get("revenue", 0) or 0)
        hourly_rows = query_all(
            conn,
            """
            SELECT HOUR(time_in) AS hr, COUNT(*) AS cnt
            FROM parking_sessions
            WHERE DATE(time_in) = CURDATE()
            GROUP BY HOUR(time_in)
            ORDER BY hr ASC
            """,
        )
        member_cnt_row = query_one(conn, "SELECT COUNT(*) AS cnt FROM members")
        card_cnt_row = query_one(conn, "SELECT COUNT(*) AS cnt FROM cards")
        daily_in_rows = query_all(
            conn,
            """
            SELECT DATE(time_in) AS day_date, COUNT(*) AS entries
            FROM parking_sessions
            WHERE time_in >= %s AND time_in < %s
            GROUP BY DATE(time_in)
            """,
            (first_traffic_day, next_day),
        )
        recent_sessions = _serialize_rows(
            query_all(
                conn,
                """
                SELECT id, rfid_uid, vehicle_type, plate_in, plate_out, time_in, time_out, fee, status
                FROM parking_sessions
                ORDER BY COALESCE(time_out, time_in) DESC, id DESC
                LIMIT 5
                """,
            )
        )
        recent_logs = _serialize_rows(
            query_all(conn, "SELECT id, level, source, message, created_at FROM system_logs ORDER BY id DESC LIMIT 4")
        )
        recent_payments = _serialize_rows(
            query_all(
                conn,
                """
                SELECT id, rfid_uid, plate_in, plate_out, payment_method, fee, time_out
                FROM parking_sessions
                WHERE status = 'completed' AND time_out IS NOT NULL
                ORDER BY time_out DESC, id DESC
                LIMIT 3
                """,
            )
        )

    revenue_by_day = {row["day_date"]: row for row in daily_revenue_rows}
    entries_by_day = {row["day_date"]: int(row["entries"]) for row in daily_in_rows}
    daily_revenue = []
    daily_traffic = []
    for offset in range(60):
        day = first_revenue_day + timedelta(days=offset)
        totals = revenue_by_day.get(day, {})
        date_fields = {"day_date": day.isoformat(), "day_label": day.strftime("%d/%m")}
        revenue = int(totals.get("revenue", 0))
        turns = int(totals.get("turns", 0))
        daily_revenue.append({
            **date_fields,
            "turns": turns,
            "revenue": revenue,
            "wallet": int(totals.get("wallet", 0)),
            "cash": int(totals.get("cash", 0)),
        })
        if day >= first_traffic_day:
            daily_traffic.append({**date_fields, "entries": entries_by_day.get(day, 0), "exits": turns, "revenue": revenue})

    return {
        "total_slots": len(slots) or 4,
        "empty_slots": empty_slots,
        "occupied_slots": occupied_slots,
        "active_vehicles": int((parked_row or {}).get("cnt", 0)),
        "today_entries": int((today_in_row or {}).get("cnt", 0)),
        "today_exits": int((today_out_row or {}).get("cnt", 0)),
        "today_revenue": int((today_rev_row or {}).get("total", 0)),
        "month_revenue": int((month_rev_row or {}).get("total", 0)),
        "total_revenue": int((total_rev_row or {}).get("total", 0)),
        "completed_count": int((completed_cnt_row or {}).get("cnt", 0)),
        "avg_fee": int(round(float((completed_cnt_row or {}).get("avg_fee", 0) or 0))),
        "alert_count": int((alert_row or {}).get("cnt", 0)),
        "total_members": int((member_cnt_row or {}).get("cnt", 0)),
        "total_cards": int((card_cnt_row or {}).get("cnt", 0)),
        "vehicle_breakdown": by_type,
        "payment_breakdown": by_payment,
        "daily_revenue": daily_revenue,
        "daily_traffic": daily_traffic,
        "hourly_traffic": hourly_rows,
        "recent_sessions": recent_sessions,
        "recent_payments": recent_payments,
        "recent_logs": recent_logs,
        "slots": slots,
        "server_time": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
    }


@app.get("/api/admin/slots")
def admin_slots() -> list[dict[str, Any]]:
    with db_session() as conn:
        return _serialize_rows(
            query_all(
                conn,
                "SELECT slot_id, CONCAT('Ô ', slot_id) AS slot_name, status, distance_cm, updated_at FROM parking_slots ORDER BY slot_id",
            )
        )


@app.get("/api/admin/sessions")
def admin_sessions(
    status: Optional[str] = Query(default=None),
    q: Optional[str] = Query(default=None),
    limit: int = Query(default=50, ge=1, le=200),
) -> list[dict[str, Any]]:
    clauses: list[str] = []
    params: list[Any] = []

    if status and status != "all":
        clauses.append("s.status = %s")
        params.append(status)
    if q:
        like = f"%{q.strip()}%"
        clauses.append("(s.plate_in LIKE %s OR s.plate_out LIKE %s OR s.rfid_uid LIKE %s)")
        params.extend([like, like, like])

    where_sql = f"WHERE {' AND '.join(clauses)}" if clauses else ""
    sql = f"""
        SELECT s.*, IF(s.slot_id IS NULL, NULL, CONCAT('Ô ', s.slot_id)) AS slot_name
        FROM parking_sessions s
        {where_sql}
        ORDER BY s.id DESC
        LIMIT %s
    """
    params.append(limit)
    with db_session() as conn:
        return _serialize_rows(query_all(conn, sql, tuple(params)))


@app.get("/api/admin/transactions")
def admin_transactions(limit: int = Query(default=50, ge=1, le=200)) -> list[dict[str, Any]]:
    with db_session() as conn:
        return _serialize_rows(
            query_all(
                conn,
                """
                SELECT t.*, m.full_name
                FROM transactions t
                LEFT JOIN members m ON t.student_id = m.student_id
                ORDER BY t.id DESC
                LIMIT %s
                """,
                (limit,),
            )
        )


@app.get("/api/admin/members")
def admin_members() -> list[dict[str, Any]]:
    with db_session() as conn:
        return _serialize_rows(
            query_all(
                conn,
                """
                SELECT m.*, c.in_use
                FROM members m
                JOIN cards c ON m.rfid_uid = c.rfid_uid
                ORDER BY m.student_id
                """,
            )
        )


@app.get("/api/admin/logs")
def admin_logs(limit: int = Query(default=40, ge=1, le=200)) -> list[dict[str, Any]]:
    with db_session() as conn:
        return _serialize_rows(
            query_all(conn, "SELECT * FROM system_logs ORDER BY id DESC LIMIT %s", (limit,))
        )


# ==================== SHARED WRITE API (FOR HMI / HARDWARE / AI) ====================


class SlotItemIn(BaseModel):
    slot_id: int = Field(..., ge=1, le=4)
    status: Literal["empty", "occupied", "misaligned", "error"]
    distance_cm: Optional[float] = None


class SlotsSyncIn(BaseModel):
    slots: list[SlotItemIn]


class GateEntryIn(BaseModel):
    rfid_uid: str
    plate_in: str
    vehicle_type: Literal["oto", "xe_tai"] = "oto"
    slot_id: Optional[int] = Field(default=None, ge=1, le=4)


class GateExitIn(BaseModel):
    rfid_uid: str
    plate_out: str
    payment_method: Literal["wallet", "cash"] = "cash"


class HmiNfcScanIn(BaseModel):
    rfid_uid: str
    gate: Literal["VAO", "RA"] = "VAO"
    plate: Optional[str] = None
    vehicle_type: Literal["oto", "xe_tai"] = "oto"
    slot_id: Optional[int] = Field(default=None, ge=1, le=4)


@app.post("/api/hmi/slots")
def sync_slots(body: SlotsSyncIn) -> dict[str, Any]:
    with db_session() as conn:
        for item in body.slots:
            execute_sql(
                conn,
                """
                INSERT INTO parking_slots (slot_id, status, distance_cm)
                VALUES (%s, %s, %s)
                ON DUPLICATE KEY UPDATE status = VALUES(status), distance_cm = VALUES(distance_cm)
                """,
                (item.slot_id, item.status, item.distance_cm),
            )
    return {"updated": len(body.slots)}


@app.post("/api/gate/entry")
def record_gate_entry(body: GateEntryIn) -> dict[str, Any]:
    with db_session() as conn:
        card = query_one(conn, "SELECT * FROM cards WHERE rfid_uid = %s", (body.rfid_uid,))
        if not card:
            raise HTTPException(status_code=404, detail="Thẻ RFID không tồn tại")
        if card["is_locked"]:
            execute_sql(
                conn,
                "INSERT INTO system_logs (source, level, message) VALUES ('SECURITY', 'danger', %s)",
                (f"Từ chối thẻ bị khóa tại cổng vào: {body.rfid_uid}",),
            )
            raise HTTPException(status_code=403, detail="Thẻ RFID đang bị khóa")

        sid = execute_sql(
            conn,
            """
            INSERT INTO parking_sessions (rfid_uid, slot_id, card_type, vehicle_type, plate_in, status)
            VALUES (%s, %s, %s, %s, %s, 'parked')
            """,
            (body.rfid_uid, body.slot_id, card["card_type"], body.vehicle_type, body.plate_in),
        )
        execute_sql(conn, "UPDATE cards SET in_use = 1 WHERE rfid_uid = %s", (body.rfid_uid,))
        execute_sql(
            conn,
            "INSERT INTO system_logs (session_id, source, level, message) VALUES (%s, 'GATE_IN', 'info', %s)",
            (sid, f"Xe {body.plate_in} vào bãi (Thẻ {body.rfid_uid})"),
        )
    return {"session_id": sid, "status": "parked"}


@app.post("/api/gate/exit")
def record_gate_exit(body: GateExitIn) -> dict[str, Any]:
    with db_session() as conn:
        session = query_one(
            conn,
            """
            SELECT * FROM parking_sessions
            WHERE rfid_uid = %s AND status IN ('parked', 'awaiting_cash')
            ORDER BY id DESC LIMIT 1
            """,
            (body.rfid_uid,),
        )
        if not session:
            raise HTTPException(status_code=404, detail="Không tìm thấy phiên gửi đang mở")

        if session["plate_in"].strip().upper() != body.plate_out.strip().upper():
            execute_sql(
                conn,
                "UPDATE parking_sessions SET plate_out = %s, status = 'alert_mismatch' WHERE id = %s",
                (body.plate_out, session["id"]),
            )
            execute_sql(
                conn,
                "INSERT INTO system_logs (session_id, source, level, message) VALUES (%s, 'SECURITY', 'danger', %s)",
                (session["id"], f"CẢNH BÁO TRÁO XE! Vào [{session['plate_in']}] != Ra [{body.plate_out}]"),
            )
            raise HTTPException(status_code=403, detail="Biển số ra không khớp biển số vào")

        now = datetime.now()
        hours = max(1, math.ceil((now - session["time_in"]).total_seconds() / 3600))
        rate = TARIFF_VND_PER_HOUR.get(session["vehicle_type"], 10000)
        fee = hours * rate

        execute_sql(
            conn,
            """
            UPDATE parking_sessions
            SET plate_out = %s, time_out = %s, fee = %s, payment_method = %s, status = 'completed'
            WHERE id = %s
            """,
            (body.plate_out, now.strftime("%Y-%m-%d %H:%M:%S"), fee, body.payment_method, session["id"]),
        )
        execute_sql(conn, "UPDATE cards SET in_use = 0 WHERE rfid_uid = %s", (body.rfid_uid,))

        member = query_one(conn, "SELECT * FROM members WHERE rfid_uid = %s", (body.rfid_uid,))
        if body.payment_method == "wallet" and member:
            execute_sql(conn, "UPDATE members SET balance = balance - %s WHERE student_id = %s", (fee, member["student_id"]))
            execute_sql(
                conn,
                """
                INSERT INTO transactions (student_id, rfid_uid, tx_type, amount, description, created_at)
                VALUES (%s, %s, 'parking_fee_wallet', %s, %s, NOW())
                """,
                (member["student_id"], body.rfid_uid, -fee, f"Trừ phí đỗ xe {body.plate_out} ({hours} giờ)"),
            )
        else:
            execute_sql(
                conn,
                """
                INSERT INTO transactions (student_id, rfid_uid, tx_type, amount, description, created_at)
                VALUES (NULL, %s, 'parking_fee_cash', %s, %s, NOW())
                """,
                (body.rfid_uid, fee, f"Thu tiền mặt {body.plate_out} ({hours} giờ)"),
            )

        execute_sql(
            conn,
            "INSERT INTO system_logs (session_id, source, level, message) VALUES (%s, 'GATE_OUT', 'info', %s)",
            (session["id"], f"Xe {body.plate_out} ra bãi - Phí {fee:,}đ ({body.payment_method})"),
        )
    return {"session_id": session["id"], "fee": fee, "status": "completed"}


@app.post("/api/hmi/nfc-scan")
def hmi_nfc_scan(body: HmiNfcScanIn) -> dict[str, Any]:
    uid = body.rfid_uid.strip().upper()
    if not uid:
        raise HTTPException(status_code=400, detail="Thiếu mã thẻ RFID/NFC")

    with db_session() as conn:
        card = query_one(conn, "SELECT * FROM cards WHERE UPPER(rfid_uid) = %s", (uid,))
        if not card:
            execute_sql(
                conn,
                "INSERT INTO system_logs (source, level, message) VALUES ('SECURITY', 'warning', %s)",
                (f"Quẹt thẻ NFC chưa đăng ký: {uid}",),
            )
            raise HTTPException(status_code=404, detail=f"Thẻ {uid} chưa đăng ký trong hệ thống")

        member = query_one(conn, "SELECT * FROM members WHERE UPPER(rfid_uid) = %s", (uid,))
        if card.get("is_locked") or (member and member.get("is_locked")):
            execute_sql(
                conn,
                "INSERT INTO system_logs (source, level, message) VALUES ('SECURITY', 'danger', %s)",
                (f"Từ chối thẻ bị khóa tại cổng {body.gate}: {uid}",),
            )
            raise HTTPException(status_code=403, detail=f"Thẻ {uid} đang bị khóa")

        canonical_uid = card["rfid_uid"]
        member_name = member["full_name"] if member else "Khách vãng lai"
        raw_plate = (body.plate or "").strip().upper()

        if body.gate == "VAO":
            plate_in = (
                raw_plate
                if raw_plate and raw_plate not in ("UNKNOWN", "--")
                else (member["registered_plate"] if member else "KHACH-VANG-LAI")
            )
            vtype = member["vehicle_type"] if member else body.vehicle_type
            sid = execute_sql(
                conn,
                """
                INSERT INTO parking_sessions (rfid_uid, slot_id, card_type, vehicle_type, plate_in, status)
                VALUES (%s, %s, %s, %s, %s, 'parked')
                """,
                (canonical_uid, body.slot_id, card["card_type"], vtype, plate_in),
            )
            execute_sql(conn, "UPDATE cards SET in_use = 1 WHERE rfid_uid = %s", (canonical_uid,))
            execute_sql(
                conn,
                "INSERT INTO system_logs (session_id, source, level, message) VALUES (%s, 'GATE_IN', 'info', %s)",
                (sid, f"NFC cổng vào: {plate_in} ({canonical_uid})"),
            )
            return {
                "ok": True,
                "action": "entry",
                "rfid_uid": canonical_uid,
                "plate": plate_in,
                "vehicle_type": vtype,
                "member_name": member_name,
                "balance": int(member["balance"]) if member else None,
                "session_id": sid,
            }

        # Cổng RA
        session = query_one(
            conn,
            """
            SELECT * FROM parking_sessions
            WHERE rfid_uid = %s AND status IN ('parked', 'awaiting_cash')
            ORDER BY id DESC LIMIT 1
            """,
            (canonical_uid,),
        )
        if not session:
            raise HTTPException(status_code=404, detail=f"Thẻ {canonical_uid} chưa có lượt xe đang gửi")

        plate_out = raw_plate if raw_plate and raw_plate not in ("UNKNOWN", "--") else session["plate_in"]
        if session["plate_in"].strip().upper() != plate_out:
            execute_sql(
                conn,
                "UPDATE parking_sessions SET plate_out = %s, status = 'alert_mismatch' WHERE id = %s",
                (plate_out, session["id"]),
            )
            execute_sql(
                conn,
                "INSERT INTO system_logs (session_id, source, level, message) VALUES (%s, 'SECURITY', 'danger', %s)",
                (session["id"], f"CẢNH BÁO TRÁO XE NFC! Vào [{session['plate_in']}] != Ra [{plate_out}]"),
            )
            raise HTTPException(status_code=403, detail=f"Sai biển số ({session['plate_in']} != {plate_out})")

        now = datetime.now()
        hours = max(1, math.ceil((now - session["time_in"]).total_seconds() / 3600))
        rate = TARIFF_VND_PER_HOUR.get(session["vehicle_type"], 10000)
        fee = hours * rate
        pay_method = "wallet" if (member and int(member.get("balance", 0)) >= fee) else "cash"

        execute_sql(
            conn,
            """
            UPDATE parking_sessions
            SET plate_out = %s, time_out = %s, fee = %s, payment_method = %s, status = 'completed'
            WHERE id = %s
            """,
            (plate_out, now.strftime("%Y-%m-%d %H:%M:%S"), fee, pay_method, session["id"]),
        )
        execute_sql(conn, "UPDATE cards SET in_use = 0 WHERE rfid_uid = %s", (canonical_uid,))

        new_balance = int(member["balance"]) if member else None
        if pay_method == "wallet" and member:
            execute_sql(conn, "UPDATE members SET balance = balance - %s WHERE student_id = %s", (fee, member["student_id"]))
            new_balance = int(member["balance"]) - fee
            execute_sql(
                conn,
                """
                INSERT INTO transactions (student_id, rfid_uid, tx_type, amount, description, created_at)
                VALUES (%s, %s, 'parking_fee_wallet', %s, %s, NOW())
                """,
                (member["student_id"], canonical_uid, -fee, f"Trừ phí đỗ xe {plate_out} ({hours} giờ)"),
            )
        else:
            execute_sql(
                conn,
                """
                INSERT INTO transactions (student_id, rfid_uid, tx_type, amount, description, created_at)
                VALUES (NULL, %s, 'parking_fee_cash', %s, %s, NOW())
                """,
                (canonical_uid, fee, f"Thu tiền mặt {plate_out} ({hours} giờ)"),
            )

        execute_sql(
            conn,
            "INSERT INTO system_logs (session_id, source, level, message) VALUES (%s, 'GATE_OUT', 'info', %s)",
            (session["id"], f"NFC cổng ra: {plate_out} · Phí {fee:,}đ ({pay_method})"),
        )
        return {
            "ok": True,
            "action": "exit",
            "rfid_uid": canonical_uid,
            "plate": plate_out,
            "vehicle_type": session["vehicle_type"],
            "fee": fee,
            "hours": hours,
            "payment_method": pay_method,
            "member_name": member_name,
            "balance": new_balance,
            "session_id": session["id"],
        }


# ==================== CUSTOMER MOBILE APP API ====================


class CustomerLoginIn(BaseModel):
    student_id: str
    password: str = Field(..., min_length=6, max_length=128)


class CustomerRegisterIn(BaseModel):
    student_id: str = Field(..., min_length=3, max_length=32)
    full_name: str = Field(..., min_length=2, max_length=120)
    role: Literal["student", "lecturer"] = "student"
    registered_plate: str = Field(..., min_length=4, max_length=32)
    vehicle_type: Literal["oto", "xe_tai"] = "oto"
    rfid_uid: Optional[str] = Field(default=None, max_length=64)
    password: str = Field(..., min_length=6, max_length=128)


class CustomerTopupIn(CustomerLoginIn):
    amount: int = Field(..., ge=10000, le=5000000)


TopupMethod = Literal["bank_transfer", "momo", "credit_card"]


class CustomerSimulatedTopupIn(CustomerTopupIn):
    payment_method: TopupMethod
    request_id: UUID4


TOPUP_METHOD_LABELS = {
    "bank_transfer": "Chuyển khoản ngân hàng",
    "momo": "Ví MoMo",
    "credit_card": "Thẻ tín dụng",
}


class CustomerLockIn(CustomerLoginIn):
    locked: bool


@app.get("/api/customer/slots")
def customer_slots() -> dict[str, Any]:
    with db_session() as conn:
        slots = _serialize_rows(
            query_all(
                conn,
                "SELECT slot_id, CONCAT('Ô ', slot_id) AS slot_name, status, updated_at FROM parking_slots ORDER BY slot_id",
            )
        )
    empty_cnt = sum(1 for s in slots if s["status"] == "empty")
    return {"total": len(slots) or 4, "empty": empty_cnt, "slots": slots}


@app.post("/api/customer/login")
def customer_login(body: CustomerLoginIn) -> dict[str, Any]:
    with db_session() as conn:
        member = _authenticate_customer(conn, body)

        if isinstance(member.get("created_at"), datetime):
            member["created_at"] = _serialize_dt(member["created_at"])

        sessions = _serialize_rows(
            query_all(
                conn,
                """
                SELECT id, plate_in, plate_out, time_in, time_out, fee, payment_method, status
                FROM parking_sessions
                WHERE rfid_uid = %s
                  AND (plate_in = %s OR plate_out = %s)
                ORDER BY id DESC
                LIMIT 15
                """,
                (member["rfid_uid"], member["registered_plate"], member["registered_plate"]),
            )
        )
        transactions = _serialize_rows(
            query_all(
                conn,
                """
                SELECT id, student_id, rfid_uid, tx_type, amount, description, created_at, topup_request_id
                FROM transactions
                WHERE rfid_uid = %s
                  AND student_id = %s
                  AND (tx_type = 'topup' OR description LIKE %s)
                ORDER BY id DESC
                LIMIT 15
                """,
                (member["rfid_uid"], member["student_id"], f"%{member['registered_plate']}%"),
            )
        )
    return {"member": member, "sessions": sessions, "transactions": transactions}


@app.post("/api/customer/register")
def customer_register(body: CustomerRegisterIn) -> dict[str, Any]:
    student_id = body.student_id.strip()
    full_name = body.full_name.strip()
    registered_plate = body.registered_plate.strip().upper()
    if not student_id or not full_name or not registered_plate:
        raise HTTPException(status_code=400, detail="Vui lòng điền đầy đủ mã thành viên, họ tên và biển số xe")

    rfid_uid = (body.rfid_uid or "").strip().upper()
    if not rfid_uid:
        suffix = student_id[-4:] if len(student_id) >= 4 else student_id
        rfid_uid = f"MEM-{suffix}-{uuid4().hex[:4].upper()}"

    with db_session() as conn:
        if query_one(conn, "SELECT student_id FROM members WHERE student_id = %s", (student_id,)):
            raise HTTPException(status_code=409, detail="Mã thành viên đã tồn tại")
        if query_one(conn, "SELECT student_id FROM members WHERE rfid_uid = %s", (rfid_uid,)):
            raise HTTPException(status_code=409, detail="Mã thẻ RFID đã được gán cho thành viên khác")

        existing_card = query_one(conn, "SELECT rfid_uid, card_type FROM cards WHERE rfid_uid = %s", (rfid_uid,))
        if not existing_card:
            execute_sql(
                conn,
                "INSERT INTO cards (rfid_uid, card_type, label, is_locked, in_use) VALUES (%s, 'member', %s, 0, 0)",
                (rfid_uid, f"Thẻ {full_name}"[:100]),
            )
        elif existing_card.get("card_type") != "member":
            execute_sql(
                conn,
                "UPDATE cards SET card_type = 'member', label = %s WHERE rfid_uid = %s",
                (f"Thẻ {full_name}"[:100], rfid_uid),
            )

        execute_sql(
            conn,
            """
            INSERT INTO members (student_id, full_name, role, rfid_uid, registered_plate, vehicle_type, balance, password_hash, is_locked)
            VALUES (%s, %s, %s, %s, %s, %s, 0, SHA2(%s, 256), 0)
            """,
            (student_id, full_name, body.role, rfid_uid, registered_plate, body.vehicle_type, body.password),
        )
        execute_sql(
            conn,
            "INSERT INTO system_logs (source, level, message) VALUES ('MOBILE_APP', 'info', %s)",
            (f"Đăng ký thành viên mới: {full_name} ({student_id}) - {registered_plate}"[:255],),
        )

        member = query_one(conn, "SELECT * FROM members WHERE student_id = %s", (student_id,))
        if member:
            member.pop("password_hash", None)
            if isinstance(member.get("created_at"), datetime):
                member["created_at"] = _serialize_dt(member["created_at"])

    return {"member": member, "sessions": [], "transactions": []}


@app.post("/api/customer/topup")
def customer_topup(body: CustomerTopupIn) -> dict[str, Any]:
    return {"balance": _record_customer_topup(body)["balance"]}


@app.post("/api/customer/topup/simulate")
def customer_simulated_topup(body: CustomerSimulatedTopupIn) -> dict[str, Any]:
    return _record_customer_topup(body, payment_method=body.payment_method, request_id=str(body.request_id))


def _record_customer_topup(
    body: CustomerTopupIn,
    *,
    payment_method: TopupMethod | None = None,
    request_id: str | None = None,
) -> dict[str, Any]:
    with db_session() as conn:
        # Serialize balance updates and retries for this member in the same transaction.
        member = _authenticate_customer(conn, body, for_update=True)
        student_id = member["student_id"]
        if request_id:
            existing = query_one(
                conn,
                """
                SELECT id, student_id, rfid_uid, tx_type, amount, description, created_at,
                       topup_request_id, topup_method
                FROM transactions
                WHERE student_id = %s AND topup_request_id = %s
                """,
                (student_id, request_id),
            )
            if existing:
                if existing["amount"] != body.amount or existing["topup_method"] != payment_method:
                    raise HTTPException(status_code=409, detail="Mã yêu cầu đã được dùng cho giao dịch khác")
                return {"balance": int(member["balance"]), "transaction": _serialize_rows([existing])[0]}

        description = (
            f"Nạp tiền mô phỏng · {TOPUP_METHOD_LABELS[payment_method]}"
            if payment_method
            else f"Nạp tiền ví qua App (+{body.amount:,}đ)"
        )
        execute_sql(conn, "UPDATE members SET balance = balance + %s WHERE student_id = %s", (body.amount, student_id))
        transaction_id = execute_sql(
            conn,
            """
            INSERT INTO transactions (student_id, rfid_uid, tx_type, amount, description, topup_request_id, topup_method)
            VALUES (%s, %s, 'topup', %s, %s, %s, %s)
            """,
            (student_id, member["rfid_uid"], body.amount, description, request_id, payment_method),
        )
        transaction = query_one(
            conn,
            """
            SELECT id, student_id, rfid_uid, tx_type, amount, description, created_at,
                   topup_request_id, topup_method
            FROM transactions WHERE id = %s
            """,
            (transaction_id,),
        )
    return {"balance": int(member["balance"]) + body.amount, "transaction": _serialize_rows([transaction])[0]}


@app.post("/api/customer/lock-card")
def customer_lock_card(body: CustomerLockIn) -> dict[str, Any]:
    flag = 1 if body.locked else 0
    with db_session() as conn:
        member = _authenticate_customer(conn, body)
        execute_sql(conn, "UPDATE cards SET is_locked = %s WHERE rfid_uid = %s", (flag, member["rfid_uid"]))
        execute_sql(conn, "UPDATE members SET is_locked = %s WHERE student_id = %s", (flag, member["student_id"]))
        execute_sql(
            conn,
            "INSERT INTO system_logs (source, level, message) VALUES ('MOBILE_APP', %s, %s)",
            ("warning" if body.locked else "info", f"Khách {member['full_name']} ({member['rfid_uid']}) đã {'KHÓA' if body.locked else 'MỞ KHÓA'} thẻ từ App"),
        )
    return {"is_locked": body.locked}


def _authenticate_customer(conn: Any, body: CustomerLoginIn, *, for_update: bool = False) -> dict[str, Any]:
    lock = " FOR UPDATE" if for_update else ""
    member = query_one(
        conn,
        "SELECT * FROM members WHERE student_id = %s AND password_hash = SHA2(%s, 256)" + lock,
        (body.student_id.strip(), body.password),
    )
    if not member:
        raise HTTPException(status_code=401, detail="Mã thành viên hoặc mật khẩu không đúng")
    member.pop("password_hash", None)
    return member


# ==================== TÍCH HỢP CAMERA AI (/api/ai/...) ====================
_AI_SERVER_DIR = ROOT_DIR / "phan_cung_esp32" / "hmi_servo"
if str(_AI_SERVER_DIR) not in sys.path:
    sys.path.insert(0, str(_AI_SERVER_DIR))

try:
    import hmi_ai_server as _hmi_ai

    for _route in _hmi_ai.app.router.routes:
        if getattr(_route, "path", "").startswith("/api/ai"):
            app.router.routes.append(_route)
except Exception as _ai_exc:  # Thiếu thư viện AI (vd: easyocr/ultralytics) -> vẫn cho Backend chạy bình thường
    _ai_err_msg = f"Module Camera AI chưa sẵn sàng ({_ai_exc}). Hãy cài đủ thư viện AI (vd: pip install easyocr)."

    @app.api_route("/api/ai/{rest:path}", methods=["GET", "POST", "PUT", "DELETE"])
    def _ai_unavailable(rest: str) -> dict[str, Any]:
        raise HTTPException(status_code=503, detail=_ai_err_msg)


if __name__ == "__main__":
    import uvicorn

    uvicorn.run("app:app", host="0.0.0.0", port=8000, reload=True)
