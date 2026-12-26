"""Shared FastAPI Backend (MySQL 8.0) serving HMI and Admin Monitoring Dashboard."""

from __future__ import annotations

import math
import telemetry
import re
import sys
import time
from contextlib import asynccontextmanager
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any, Literal, Optional
from uuid import uuid4

from fastapi import FastAPI, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse, RedirectResponse
from pydantic import UUID4, BaseModel, Field

from database import TARIFF_VND_PER_HOUR, db_session, execute_sql, init_db, query_all, query_one

ROOT_DIR = Path(__file__).resolve().parent.parent
QUAN_TRI_DIR = ROOT_DIR / "quan_tri"
HMI_DIR = ROOT_DIR / "hmi"
HMI_CONFIRMATION_MAX_AGE = 2.0


@asynccontextmanager
async def lifespan(_app: FastAPI):
    init_db()
    client = telemetry.start()
    try:
        yield
    finally:
        if client:
            client.disconnect()
            client.loop_stop()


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


@app.get("/api/hmi/telemetry")
def read_telemetry():
    return telemetry.latest()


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
            "SELECT COUNT(*) AS cnt FROM parking_sessions WHERE status NOT IN ('entry_pending','entry_cancelled') AND DATE(time_in) = CURDATE()",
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
            "SELECT COUNT(*) AS cnt FROM system_logs WHERE level='danger' AND created_at >= CURDATE()",
        )
        by_type = query_all(
            conn,
            """
            SELECT vehicle_type, COUNT(*) AS cnt,
                   COALESCE(SUM(CASE WHEN status='completed' THEN fee ELSE 0 END), 0) AS revenue
            FROM parking_sessions WHERE status NOT IN ('entry_pending','entry_cancelled')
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
            WHERE status NOT IN ('entry_pending','entry_cancelled') AND DATE(time_in) = CURDATE()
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
            WHERE status NOT IN ('entry_pending','entry_cancelled') AND time_in >= %s AND time_in < %s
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
    clauses: list[str] = ["s.status <> 'entry_cancelled'"]
    params: list[Any] = []

    if status == "exit_pending":
        clauses.append("s.exit_token IS NOT NULL AND s.status IN ('parked','awaiting_cash')")
    elif status and status != "all":
        clauses.append("s.status = %s")
        params.append(status)
        if status in ("parked","awaiting_cash"):
            clauses.append("s.exit_token IS NULL")
    if q:
        like = f"%{q.strip()}%"
        plate = _plate_key(q)
        if plate:
            clauses.append("""(REGEXP_REPLACE(UPPER(s.plate_in), '[^A-Z0-9]', '') LIKE %s
                            OR REGEXP_REPLACE(UPPER(s.plate_out), '[^A-Z0-9]', '') LIKE %s
                            OR s.rfid_uid LIKE %s)""")
            params.extend([f"%{plate}%", f"%{plate}%", like])
        else:
            clauses.append("s.rfid_uid LIKE %s")
            params.append(like)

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
        rows = query_all(conn, sql, tuple(params))
        for row in rows:
            row.pop("entry_token", None)
            if row.pop("exit_token", None) and row["status"] in ("parked","awaiting_cash"):
                row["status"] = "exit_pending"
        return _serialize_rows(rows)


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
    slot_id: Optional[int] = Field(default=None, ge=1, le=4)
    entry_visit: int | None = Field(default=None, ge=1, le=4294967295)
    entry_scan: int | None = Field(default=None, ge=1, le=4294967295)


class HmiGateOutcomeIn(BaseModel):
    token: UUID4
    accepted: bool


@app.post("/api/hmi/slots")
def sync_slots(body: SlotsSyncIn) -> dict[str, Any]:
    with db_session() as conn:
        for item in body.slots:
            execute_sql(
                conn,
                """
                INSERT INTO parking_slots (slot_id, status, distance_cm, updated_at)
                VALUES (%s, %s, %s, NOW())
                ON DUPLICATE KEY UPDATE status = VALUES(status), distance_cm = VALUES(distance_cm), updated_at = NOW()
                """,
                (item.slot_id, item.status, item.distance_cm),
            )
    return {"updated": len(body.slots)}


@app.post("/api/gate/entry")
def record_gate_entry(body: GateEntryIn) -> dict[str, Any]:
    with db_session() as conn:
        bays = query_all(conn, "SELECT slot_id, status FROM parking_slots ORDER BY slot_id FOR UPDATE")
        card, member = _read_hmi_card(conn, body.rfid_uid, for_update=True)
        if not _plate_key(body.plate_in):
            raise HTTPException(status_code=422, detail="Thiếu biển số")
        if member and _plate_key(member["registered_plate"]) != _plate_key(body.plate_in):
            return _reject_hmi_plate(conn, member["registered_plate"], body.plate_in)
        _check_capacity(conn, bays, card["rfid_uid"], body.slot_id, body.plate_in)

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
        card, member = _read_hmi_card(conn, body.rfid_uid, for_update=True)
        session = query_one(conn, """
            SELECT * FROM parking_sessions WHERE rfid_uid=%s AND status IN ('parked','awaiting_cash')
            ORDER BY id DESC LIMIT 1 FOR UPDATE
        """, (card["rfid_uid"],))
        if not session:
            raise HTTPException(status_code=404, detail="Không tìm thấy phiên gửi đang mở")
        if session["exit_token"]:
            raise HTTPException(status_code=409, detail="Đang chờ ESP32 xác nhận")
        if not _plate_key(body.plate_out) or _plate_key(session["plate_in"]) != _plate_key(body.plate_out):
            return _reject_hmi_plate(conn, session["plate_in"], body.plate_out, session["id"])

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

        if body.payment_method == "wallet" and (not member or member["balance"] < fee):
            raise HTTPException(status_code=409, detail="Ví không đủ số dư hoặc chưa liên kết")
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


def _check_capacity(conn, bays, uid, slot_id, plate):
    active = query_all(conn, """
        SELECT rfid_uid, slot_id, plate_in FROM parking_sessions
        WHERE status IN ('parked','awaiting_cash','alert_mismatch','entry_pending') FOR UPDATE
    """)
    if any(r["rfid_uid"] == uid or _plate_key(r["plate_in"]) == _plate_key(plate) for r in active):
        raise HTTPException(status_code=409, detail="Thẻ hoặc biển số đã có lượt gửi")
    if not any(b["status"] == "empty" for b in bays) or len(active) >= min(4, len(bays)):
        raise HTTPException(status_code=409, detail="Bãi đã đầy hoặc chỗ trống đang được giữ")
    if slot_id and (any(r["slot_id"] == slot_id for r in active) or
                    not any(b["slot_id"] == slot_id and b["status"] == "empty" for b in bays)):
        raise HTTPException(status_code=409, detail="Ô đỗ không còn trống")


def _read_hmi_card(conn, uid: str, *, for_update: bool = False):
    lock = " FOR UPDATE" if for_update else ""
    card = query_one(conn, "SELECT * FROM cards WHERE rfid_uid = %s" + lock, (uid,))
    if not card:
        raise HTTPException(status_code=404, detail=f"Thẻ {uid} chưa đăng ký trong hệ thống")
    member = query_one(conn, "SELECT * FROM members WHERE rfid_uid = %s" + lock, (card["rfid_uid"],))
    if card["is_locked"] or (member and member["is_locked"]):
        raise HTTPException(status_code=403, detail=f"Thẻ {uid} đang bị khóa")
    return card, member


def _plate_key(plate: str) -> str:
    return re.sub(r"[^A-Z0-9]", "", plate.upper())


def _reject_hmi_plate(conn, expected: str, seen: str, session_id: int | None = None) -> JSONResponse:
    detail = f"Biển số không khớp với thẻ ({expected} ≠ {seen})"
    execute_sql(
        conn,
        "INSERT INTO system_logs (session_id, source, level, message) VALUES (%s, 'SECURITY', 'danger', %s)",
        (session_id, detail),
    )
    return JSONResponse(status_code=403, content={"detail": detail})


@app.post("/api/hmi/nfc-scan", response_model=None)
def hmi_nfc_scan(body: HmiNfcScanIn) -> dict[str, Any] | JSONResponse:
    started_at = time.monotonic()
    uid = body.rfid_uid.strip().upper()
    if not uid:
        raise HTTPException(status_code=400, detail="Thiếu mã thẻ RFID/NFC")
    if body.gate == "VAO" and (not body.entry_visit or not body.entry_scan):
        raise HTTPException(status_code=409, detail="Cần quẹt thẻ NFC khi cảm biến cổng vào đang thấy xe")

    # Reject invalid cards first and release the connection while the camera reads.
    with db_session() as conn:
        _read_hmi_card(conn, uid)

    if _hmi_ai is None:
        raise HTTPException(status_code=503, detail="Server nhận diện camera chưa sẵn sàng")
    if body.gate == "VAO":
        _hmi_ai.require_overview_space()
    recognition = _hmi_ai.confirm_gate_plate(body.gate, started_at)
    confirmed_at = time.monotonic()
    plate = recognition.plate_number
    if not plate or not _plate_key(plate) or not recognition.vehicle_type:
        raise HTTPException(status_code=422, detail="Kết quả nhận diện chưa có xe và biển số hợp lệ")

    with db_session() as conn:
        bays = query_all(conn, "SELECT slot_id, status FROM parking_slots ORDER BY slot_id FOR UPDATE") if body.gate == "VAO" else []
        card, member = _read_hmi_card(conn, uid, for_update=True)
        canonical_uid = card["rfid_uid"]
        member_name = member["full_name"] if member else "Khách vãng lai"
        if time.monotonic() - confirmed_at > HMI_CONFIRMATION_MAX_AGE:
            raise HTTPException(status_code=409, detail="Kết quả camera đã hết hạn. Hãy quẹt lại thẻ.")

        if body.gate == "VAO":
            if card["card_type"] == "member" and not member:
                raise HTTPException(status_code=403, detail="Thẻ thành viên chưa có biển số đăng ký")
            if member and _plate_key(member["registered_plate"]) != _plate_key(plate):
                return _reject_hmi_plate(conn, member["registered_plate"], plate)
            _check_capacity(conn, bays, canonical_uid, body.slot_id, plate)
            _hmi_ai.require_overview_space()
            if time.monotonic() - confirmed_at > HMI_CONFIRMATION_MAX_AGE:
                raise HTTPException(status_code=409, detail="Kết quả camera đã hết hạn. Hãy quẹt lại thẻ.")
            vtype = member["vehicle_type"] if member else recognition.vehicle_type
            token = str(uuid4())
            sid = execute_sql(
                conn,
                """
                INSERT INTO parking_sessions (rfid_uid, slot_id, card_type, vehicle_type, plate_in, status, entry_token)
                VALUES (%s, %s, %s, %s, %s, 'entry_pending', %s)
                """,
                (canonical_uid, body.slot_id, card["card_type"], vtype, plate, token),
            )
            return {
                "ok": True,
                "action": "entry",
                "gate": body.gate,
                "rfid_uid": canonical_uid,
                "plate": plate,
                "vehicle_type": vtype,
                "member_name": member_name,
                "balance": int(member["balance"]) if member else None,
                "session_id": sid,
                "entry_token": token,
                "entry_visit": body.entry_visit,
                "entry_scan": body.entry_scan,
            }

        session = query_one(
            conn,
            """
            SELECT * FROM parking_sessions
            WHERE rfid_uid = %s AND status IN ('parked', 'awaiting_cash')
            ORDER BY id DESC LIMIT 1 FOR UPDATE
            """,
            (canonical_uid,),
        )
        if not session:
            raise HTTPException(status_code=404, detail=f"Thẻ {canonical_uid} chưa có lượt xe đang gửi")

        if session["exit_token"]:
            raise HTTPException(status_code=409, detail="Lượt ra đang chờ phản hồi ESP32")
        if _plate_key(session["plate_in"]) != _plate_key(plate):
            return _reject_hmi_plate(conn, session["plate_in"], plate, session["id"])
        plate_out = plate

        now = datetime.now()
        hours = max(1, math.ceil((now - session["time_in"]).total_seconds() / 3600))
        rate = TARIFF_VND_PER_HOUR.get(session["vehicle_type"], 10000)
        fee = hours * rate
        pay_method = "wallet" if (member and int(member.get("balance", 0)) >= fee) else "cash"

        token = str(uuid4())
        execute_sql(conn, """
            UPDATE parking_sessions SET exit_token=%s, plate_out=%s, fee=%s, payment_method=%s WHERE id=%s
        """, (token, plate_out, fee, pay_method, session["id"]))
        return {
            "ok": True,
            "action": "exit",
            "gate": body.gate,
            "rfid_uid": canonical_uid,
            "plate": plate_out,
            "vehicle_type": session["vehicle_type"],
            "fee": fee,
            "hours": hours,
            "payment_method": pay_method,
            "member_name": member_name,
            "exit_token": token,
            "session_id": session["id"],
        }


@app.post("/api/hmi/exit-outcome")
def hmi_exit_outcome(body: HmiGateOutcomeIn):
    token = str(body.token)
    with db_session() as conn:
        row = query_one(conn, "SELECT rfid_uid FROM parking_sessions WHERE exit_token=%s", (token,))
        if not row:
            if not body.accepted:
                return {"ok": True, "status": "cancelled"}
            raise HTTPException(status_code=404, detail="Không tìm thấy lượt chờ ra")
        canonical_uid = row["rfid_uid"]
        query_one(conn, "SELECT rfid_uid FROM cards WHERE rfid_uid=%s FOR UPDATE", (canonical_uid,))
        member = query_one(conn, "SELECT * FROM members WHERE rfid_uid=%s FOR UPDATE", (canonical_uid,))
        session = query_one(conn, "SELECT * FROM parking_sessions WHERE exit_token=%s FOR UPDATE", (token,))
        if not session:
            raise HTTPException(status_code=409, detail="Lượt ra đã thay đổi")
        if session["status"] == "completed" and body.accepted:
            return {"ok": True, "status": "completed"}
        if session["status"] not in ("parked", "awaiting_cash"):
            raise HTTPException(status_code=409, detail="Lượt ra không còn hiệu lực")
        if not body.accepted:
            execute_sql(conn, """
                UPDATE parking_sessions SET exit_token=NULL, plate_out=NULL, fee=0, payment_method='none' WHERE id=%s
            """, (session["id"],))
            return {"ok": True, "status": "cancelled"}
        fee, pay_method, plate_out = session["fee"], session["payment_method"], session["plate_out"]
        hours = fee // TARIFF_VND_PER_HOUR[session["vehicle_type"]]
        if pay_method == "wallet" and (not member or member["balance"] < fee):
            raise HTTPException(status_code=409, detail="Cần đối soát số dư")
        execute_sql(conn, "UPDATE parking_sessions SET status='completed', time_out=NOW() WHERE id=%s", (session["id"],))
        execute_sql(conn, "UPDATE cards SET in_use = 0 WHERE rfid_uid = %s", (canonical_uid,))

        if pay_method == "wallet" and member:
            execute_sql(conn, "UPDATE members SET balance = balance - %s WHERE student_id = %s", (fee, member["student_id"]))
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
        return {"ok": True, "status": "completed"}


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


@app.post("/api/hmi/entry-outcome")
def hmi_entry_outcome(body: HmiGateOutcomeIn) -> dict[str, Any]:
    with db_session() as conn:
        token = str(body.token)
        entry = query_one(conn, "SELECT rfid_uid FROM parking_sessions WHERE entry_token = %s", (token,))
        if not entry:
            raise HTTPException(status_code=404, detail="Không tìm thấy lượt chờ mở cổng")
        uid = entry["rfid_uid"]
        query_one(conn, "SELECT rfid_uid FROM cards WHERE rfid_uid = %s FOR UPDATE", (uid,))
        entry = query_one(conn, "SELECT * FROM parking_sessions WHERE entry_token = %s FOR UPDATE", (token,))
        status = "parked" if body.accepted else "entry_cancelled"
        if entry["status"] == "entry_pending":
            execute_sql(conn, "UPDATE parking_sessions SET status = %s WHERE id = %s", (status, entry["id"]))
            if body.accepted:
                execute_sql(conn, "UPDATE cards SET in_use = 1 WHERE rfid_uid = %s", (uid,))
                execute_sql(conn, """
                    INSERT INTO system_logs (session_id, source, level, message) VALUES (%s, 'GATE_IN', 'info', %s)
                """, (entry["id"], f"ESP32 chấp nhận mở cổng vào: {entry['plate_in']} ({uid})"))
        elif entry["status"] != status:
            raise HTTPException(status_code=409, detail="Kết quả mở cổng đã được ghi trước đó")
        return {"ok": True, "status": status}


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
                  AND status NOT IN ('entry_pending', 'entry_cancelled')
                  AND REGEXP_REPLACE(UPPER(plate_in), '[^A-Z0-9]', '') = %s
                ORDER BY id DESC
                LIMIT 15
                """,
                (member["rfid_uid"], _plate_key(member["registered_plate"])),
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
                ORDER BY id DESC
                LIMIT 15
                """,
                (member["rfid_uid"], member["student_id"]),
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

_hmi_ai = None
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
