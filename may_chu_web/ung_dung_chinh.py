"""FastAPI Backend + WebSocket + Optional MQTT Bridge (MySQL 8.0) for Smart Parking (Nhóm 5)."""

from __future__ import annotations

import json
import math
import os
from contextlib import asynccontextmanager
from datetime import datetime
from pathlib import Path
from typing import Any, Literal, Optional

from fastapi import FastAPI, HTTPException, Query, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from co_so_du_lieu import (
    TARIFF_VND_PER_HOUR,
    db_session,
    execute_sql,
    init_db,
    query_all,
    query_one,
)

BASE_DIR = Path(__file__).parent
STATIC_DIR = BASE_DIR / "giao_dien"
SNAPSHOT_DIR = Path(os.getenv("SNAPSHOT_DIR", BASE_DIR.parent / "snapshots"))
SNAPSHOT_DIR.mkdir(parents=True, exist_ok=True)

MQTT_BROKER = os.getenv("MQTT_BROKER", "localhost")
MQTT_PORT = int(os.getenv("MQTT_PORT", "1883"))


class LiveState:
    def __init__(self) -> None:
        self.gate_alpr: dict[str, dict[str, Any]] = {
            "in": {"plate_number": None, "vehicle_type": "oto", "vehicle_label": "Ô tô", "image_url": None, "updated_at": None},
            "out": {"plate_number": None, "vehicle_type": "oto", "vehicle_label": "Ô tô", "image_url": None, "updated_at": None},
        }
        self.gate_barrier: dict[str, str] = {"in": "closed", "out": "closed"}
        self.lighting: dict[str, Any] = {"lux": 320.0, "pwm_percent": 0, "mode": "auto", "label": "Ban ngày (Tắt)"}
        self.last_alert: Optional[dict[str, Any]] = None


state = LiveState()


class WSManager:
    def __init__(self) -> None:
        self.connections: list[WebSocket] = []

    async def connect(self, ws: WebSocket) -> None:
        await ws.accept()
        self.connections.append(ws)

    def disconnect(self, ws: WebSocket) -> None:
        if ws in self.connections:
            self.connections.remove(ws)

    async def broadcast(self, event: str, payload: dict[str, Any]) -> None:
        msg = json.dumps({"event": event, "data": payload}, ensure_ascii=False, default=float)
        dead: list[WebSocket] = []
        for ws in list(self.connections):
            try:
                await ws.send_text(msg)
            except Exception:
                dead.append(ws)
        for ws in dead:
            self.disconnect(ws)


ws_manager = WSManager()


def publish_mqtt(topic: str, payload: dict[str, Any]) -> None:
    client = getattr(app.state, "mqtt_client", None)
    if client is not None:
        try:
            client.publish(topic, json.dumps(payload, ensure_ascii=False))
        except Exception:
            pass


def add_log(source: str, message: str, level: str = "info", conn=None) -> None:
    now_iso = datetime.now().isoformat(timespec="seconds")
    sql = "INSERT INTO system_logs (level, source, message, created_at) VALUES (%s, %s, %s, %s)"
    if conn is not None:
        execute_sql(conn, sql, (level, source, message, now_iso))
        return
    with db_session() as own_conn:
        execute_sql(own_conn, sql, (level, source, message, now_iso))


def compute_fee(time_in_iso: str, time_out_iso: str, vehicle_type: str) -> int:
    t_in = datetime.fromisoformat(time_in_iso)
    t_out = datetime.fromisoformat(time_out_iso)
    hours = max(1, math.ceil((t_out - t_in).total_seconds() / 3600.0))
    return hours * TARIFF_VND_PER_HOUR.get(vehicle_type, 10000)


def normalize_plate_cmp(plate: Optional[str]) -> str:
    return "".join(ch for ch in plate.upper() if ch.isalnum()) if plate else ""


def snapshot_url_from_path(raw_path: Optional[str]) -> Optional[str]:
    return f"/snapshots/{Path(raw_path).name}" if raw_path else None


def build_dashboard_snapshot() -> dict[str, Any]:
    with db_session() as conn:
        slots = query_all(conn, "SELECT * FROM parking_slots ORDER BY slot_id")
        active_sessions = query_all(
            conn,
            "SELECT * FROM parking_sessions WHERE status IN ('parked', 'awaiting_cash', 'alert_mismatch') ORDER BY id DESC",
        )
        recent_sessions = query_all(conn, "SELECT * FROM parking_sessions ORDER BY id DESC LIMIT 15")
        logs = query_all(conn, "SELECT * FROM system_logs ORDER BY id DESC LIMIT 20")
        cards = query_all(
            conn,
            """
            SELECT c.*, m.student_id, m.full_name, m.balance, m.registered_plate
            FROM cards c
            LEFT JOIN members m ON c.rfid_uid = m.rfid_uid
            ORDER BY c.card_type, c.rfid_uid
            """,
        )
        rev_row = query_one(
            conn,
            """
            SELECT
                COALESCE(SUM(CASE WHEN status = 'completed' THEN fee ELSE 0 END), 0) AS total_revenue,
                COALESCE(SUM(CASE WHEN status = 'completed' AND payment_method = 'wallet' THEN fee ELSE 0 END), 0) AS wallet_revenue,
                COALESCE(SUM(CASE WHEN status = 'completed' AND payment_method = 'cash' THEN fee ELSE 0 END), 0) AS cash_revenue,
                COUNT(CASE WHEN status = 'completed' THEN 1 END) AS completed_count
            FROM parking_sessions
            """,
        )

    revenue = {k: int(v or 0) for k, v in (rev_row or {}).items()}
    empty_count = sum(1 for s in slots if s["status"] == "empty")
    return {
        "slots": slots,
        "empty_count": empty_count,
        "total_slots": len(slots),
        "gate_alpr": state.gate_alpr,
        "gate_barrier": state.gate_barrier,
        "lighting": state.lighting,
        "last_alert": state.last_alert,
        "active_sessions": active_sessions,
        "recent_sessions": recent_sessions,
        "cards": cards,
        "logs": logs,
        "revenue": revenue,
    }


async def push_dashboard_update() -> None:
    await ws_manager.broadcast("state_update", build_dashboard_snapshot())


@asynccontextmanager
async def lifespan(app_instance: FastAPI):
    init_db()
    app_instance.state.mqtt_client = None
    try:
        import paho.mqtt.client as mqtt

        mqtt_client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2, client_id="smart_parking_backend")
        mqtt_client.connect_async(MQTT_BROKER, MQTT_PORT, keepalive=60)
        mqtt_client.loop_start()
        app_instance.state.mqtt_client = mqtt_client
    except Exception:
        pass

    yield

    if app_instance.state.mqtt_client is not None:
        app_instance.state.mqtt_client.loop_stop()
        app_instance.state.mqtt_client.disconnect()


app = FastAPI(title="Smart Parking Nhóm 5 API (MySQL)", lifespan=lifespan)
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)
app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")
app.mount("/snapshots", StaticFiles(directory=SNAPSHOT_DIR), name="snapshots")


class ALPREventIn(BaseModel):
    gate: Literal["in", "out"]
    vehicle_type: Optional[str] = "oto"
    vehicle_label: Optional[str] = "Ô tô"
    plate_number: Optional[str] = None
    plate_raw: Optional[str] = ""
    confidence: float = 0.0
    image_path: Optional[str] = None
    timestamp: Optional[float] = None


class RFIDScanIn(BaseModel):
    gate: Literal["in", "out"]
    rfid_uid: str
    plate_override: Optional[str] = None
    vehicle_type_override: Optional[str] = None


class SlotItem(BaseModel):
    slot_id: int = Field(ge=1, le=4)
    status: Literal["empty", "occupied", "misaligned", "error"]
    distance_cm: float = 0.0


class SlotsUpdateIn(BaseModel):
    slots: list[SlotItem]


class LightingUpdateIn(BaseModel):
    lux: float
    pwm_percent: int = Field(ge=0, le=100)
    mode: str = "auto"


class CashConfirmIn(BaseModel):
    session_id: int


class ManualOpenIn(BaseModel):
    gate: Literal["in", "out"]
    reason: str = "Bảo vệ mở khẩn cấp"


class TopupIn(BaseModel):
    student_id: str
    amount: int = Field(gt=0, le=5000000)


@app.get("/")
async def serve_dashboard() -> FileResponse:
    return FileResponse(STATIC_DIR / "bang_dieu_khien.html")


@app.get("/member")
async def serve_member_app() -> FileResponse:
    return FileResponse(STATIC_DIR / "ung_dung_sinh_vien.html")


@app.websocket("/ws")
async def websocket_endpoint(ws: WebSocket) -> None:
    await ws_manager.connect(ws)
    await ws.send_text(json.dumps({"event": "state_update", "data": build_dashboard_snapshot()}, ensure_ascii=False))
    try:
        while True:
            await ws.receive_text()
    except WebSocketDisconnect:
        ws_manager.disconnect(ws)


@app.get("/api/dashboard/state")
async def get_dashboard_state() -> dict[str, Any]:
    return build_dashboard_snapshot()


@app.post("/api/alpr/event")
async def receive_alpr_event(ev: ALPREventIn) -> dict[str, Any]:
    vtype = ev.vehicle_type if ev.vehicle_type in ("oto", "xe_tai") else "oto"
    vlabel = "Xe tải" if vtype == "xe_tai" else "Ô tô"
    state.gate_alpr[ev.gate] = {
        "plate_number": ev.plate_number or ev.plate_raw or None,
        "vehicle_type": vtype,
        "vehicle_label": vlabel,
        "confidence": ev.confidence,
        "image_url": snapshot_url_from_path(ev.image_path),
        "updated_at": datetime.now().isoformat(timespec="seconds"),
    }
    add_log("AI", f"Cổng {ev.gate.upper()}: Phát hiện {vlabel} - Biển số {state.gate_alpr[ev.gate]['plate_number'] or 'Chưa đọc được'}")
    await push_dashboard_update()
    return {"ok": True, "gate_alpr": state.gate_alpr[ev.gate]}


@app.post("/api/gate/rfid")
async def handle_rfid_scan(scan: RFIDScanIn) -> dict[str, Any]:
    now_iso = datetime.now().isoformat(timespec="seconds")
    gate_info = state.gate_alpr[scan.gate]
    detected_plate = scan.plate_override or gate_info.get("plate_number") or "UNKNOWN"
    detected_vtype = scan.vehicle_type_override or gate_info.get("vehicle_type") or "oto"
    img_url = gate_info.get("image_url")

    with db_session() as conn:
        card = query_one(conn, "SELECT * FROM cards WHERE rfid_uid = %s", (scan.rfid_uid,))
        if card is None:
            add_log("RFID", f"Thẻ không hợp lệ tại cổng {scan.gate.upper()}: {scan.rfid_uid}", "warning", conn=conn)
            conn.commit()
            await push_dashboard_update()
            raise HTTPException(status_code=404, detail="Thẻ RFID không tồn tại trong hệ thống")

        if card["is_locked"]:
            state.last_alert = {"type": "locked_card", "message": f"Thẻ {scan.rfid_uid} đang bị KHÓA!", "time": now_iso}
            add_log("SECURITY", f"Từ chối thẻ bị khóa: {scan.rfid_uid}", "danger", conn=conn)
            publish_mqtt(f"parking/gate/{scan.gate}/cmd", {"open": False, "lcd_l1": "THE BI KHOA!", "lcd_l2": scan.rfid_uid[:16]})
            conn.commit()
            await push_dashboard_update()
            raise HTTPException(status_code=403, detail="Thẻ đang bị khóa")

        if scan.gate == "in":
            existing = query_one(
                conn,
                "SELECT id FROM parking_sessions WHERE rfid_uid = %s AND status IN ('parked', 'awaiting_cash')",
                (scan.rfid_uid,),
            )
            if existing:
                raise HTTPException(status_code=409, detail="Thẻ này đang ở trong bãi, chưa ra cổng")

            if card["card_type"] == "member":
                member = query_one(conn, "SELECT * FROM members WHERE rfid_uid = %s", (scan.rfid_uid,))
                if member and member["balance"] < 10000:
                    raise HTTPException(status_code=402, detail="Số dư ví thành viên không đủ (tối thiểu 10.000đ)")

            execute_sql(
                conn,
                """
                INSERT INTO parking_sessions (rfid_uid, card_type, vehicle_type, plate_in, image_in, time_in, status)
                VALUES (%s, %s, %s, %s, %s, %s, 'parked')
                """,
                (scan.rfid_uid, card["card_type"], detected_vtype, detected_plate, img_url, now_iso),
            )
            execute_sql(conn, "UPDATE cards SET in_use = 1 WHERE rfid_uid = %s", (scan.rfid_uid,))
            state.gate_barrier["in"] = "open"
            state.last_alert = None
            add_log("GATE_IN", f"Xe vào ({card['card_type']}): {detected_plate} | Thẻ {scan.rfid_uid}", conn=conn)
            publish_mqtt("parking/gate/in/cmd", {"open": True, "lcd_l1": "MOI XE VAO", "lcd_l2": detected_plate[:16]})
            conn.commit()
            await push_dashboard_update()
            return {"action": "open_gate_in", "plate": detected_plate, "card_type": card["card_type"]}

        session = query_one(
            conn,
            "SELECT * FROM parking_sessions WHERE rfid_uid = %s AND status IN ('parked', 'alert_mismatch') ORDER BY id DESC LIMIT 1",
            (scan.rfid_uid,),
        )
        if session is None:
            raise HTTPException(status_code=404, detail="Không tìm thấy lượt vào đang hoạt động cho thẻ này")

        plate_in_cmp = normalize_plate_cmp(session["plate_in"])
        plate_out_cmp = normalize_plate_cmp(detected_plate)
        if plate_in_cmp and plate_out_cmp and plate_in_cmp != "UNKNOWN" and plate_out_cmp != "UNKNOWN" and plate_in_cmp != plate_out_cmp:
            execute_sql(
                conn,
                "UPDATE parking_sessions SET status = 'alert_mismatch', plate_out = %s, image_out = %s WHERE id = %s",
                (detected_plate, img_url, session["id"]),
            )
            msg = f"CẢNH BÁO TRÁO XE! Thẻ {scan.rfid_uid}: Vào [{session['plate_in']}] != Ra [{detected_plate}]"
            state.last_alert = {"type": "mismatch", "message": msg, "time": now_iso}
            add_log("SECURITY", msg, "danger", conn=conn)
            publish_mqtt("parking/gate/out/cmd", {"open": False, "lcd_l1": "SAI BIEN SO!", "lcd_l2": "KHONG MO CONG"})
            conn.commit()
            await push_dashboard_update()
            raise HTTPException(status_code=403, detail=msg)

        fee = compute_fee(session["time_in"], now_iso, session["vehicle_type"])

        if session["card_type"] == "member":
            member = query_one(conn, "SELECT * FROM members WHERE rfid_uid = %s", (scan.rfid_uid,))
            if member and member["balance"] < fee:
                raise HTTPException(status_code=402, detail=f"Ví thành viên không đủ ({member['balance']:,}đ < {fee:,}đ)")

            if member:
                execute_sql(conn, "UPDATE members SET balance = balance - %s WHERE id = %s", (fee, member["id"]))
                execute_sql(
                    conn,
                    "INSERT INTO transactions (student_id, rfid_uid, tx_type, amount, description, created_at) VALUES (%s, %s, 'parking_fee_wallet', %s, %s, %s)",
                    (member["student_id"], scan.rfid_uid, -fee, f"Trừ phí đỗ xe {detected_plate}", now_iso),
                )
            execute_sql(
                conn,
                """
                UPDATE parking_sessions
                SET plate_out = %s, image_out = %s, time_out = %s, fee = %s, payment_method = 'wallet', status = 'completed'
                WHERE id = %s
                """,
                (detected_plate, img_url, now_iso, fee, session["id"]),
            )
            execute_sql(conn, "UPDATE cards SET in_use = 0 WHERE rfid_uid = %s", (scan.rfid_uid,))
            state.gate_barrier["out"] = "open"
            state.last_alert = None
            add_log("GATE_OUT", f"Thành viên ra: {detected_plate} | Trừ ví {fee:,}đ", conn=conn)
            publish_mqtt("parking/gate/out/cmd", {"open": True, "lcd_l1": f"PHI: {fee}D", "lcd_l2": "HEN GAP LAI"})
            conn.commit()
            await push_dashboard_update()
            return {"action": "open_gate_out", "payment": "wallet", "fee": fee, "plate": detected_plate}

        execute_sql(
            conn,
            """
            UPDATE parking_sessions
            SET plate_out = %s, image_out = %s, time_out = %s, fee = %s, payment_method = 'cash', status = 'awaiting_cash'
            WHERE id = %s
            """,
            (detected_plate, img_url, now_iso, fee, session["id"]),
        )
        add_log("GATE_OUT", f"Vãng lai chờ thu tiền: {detected_plate} | Phí {fee:,}đ", "warning", conn=conn)
        publish_mqtt("parking/gate/out/cmd", {"open": False, "lcd_l1": f"THU TIEN: {fee}D", "lcd_l2": "CHO XAC NHAN"})
        conn.commit()
        await push_dashboard_update()
        return {"action": "awaiting_cash", "session_id": session["id"], "fee": fee, "plate": detected_plate}


@app.post("/api/gate/confirm-cash")
async def confirm_cash_payment(body: CashConfirmIn) -> dict[str, Any]:
    now_iso = datetime.now().isoformat(timespec="seconds")
    with db_session() as conn:
        session = query_one(conn, "SELECT * FROM parking_sessions WHERE id = %s", (body.session_id,))
        if session is None:
            raise HTTPException(status_code=404, detail="Không tìm thấy phiên đỗ xe")
        if session["status"] not in ("awaiting_cash", "parked"):
            raise HTTPException(status_code=400, detail="Phiên này đã hoàn tất")

        fee = session["fee"] or compute_fee(session["time_in"], now_iso, session["vehicle_type"])
        time_out = session["time_out"] or now_iso
        execute_sql(
            conn,
            "UPDATE parking_sessions SET time_out = %s, fee = %s, payment_method = 'cash', status = 'completed' WHERE id = %s",
            (time_out, fee, session["id"]),
        )
        execute_sql(conn, "UPDATE cards SET in_use = 0 WHERE rfid_uid = %s", (session["rfid_uid"],))
        execute_sql(
            conn,
            "INSERT INTO transactions (student_id, rfid_uid, tx_type, amount, description, created_at) VALUES (NULL, %s, 'parking_fee_cash', %s, %s, %s)",
            (session["rfid_uid"], fee, f"Thu tiền mặt vãng lai {session['plate_in']}", now_iso),
        )

    state.gate_barrier["out"] = "open"
    state.last_alert = None
    add_log("CASH", f"Đã thu {fee:,}đ tiền mặt cho xe {session['plate_in']} -> Mở cổng ra")
    publish_mqtt("parking/gate/out/cmd", {"open": True, "lcd_l1": "DA THU TIEN", "lcd_l2": "MOI XE RA"})
    await push_dashboard_update()
    return {"ok": True, "fee": fee}


@app.post("/api/gate/manual-open")
async def manual_open_gate(body: ManualOpenIn) -> dict[str, Any]:
    state.gate_barrier[body.gate] = "open"
    add_log("MANUAL", f"Mở barie cổng {body.gate.upper()}: {body.reason}", "warning")
    publish_mqtt(f"parking/gate/{body.gate}/cmd", {"open": True, "lcd_l1": "MO KHAN CAP", "lcd_l2": "BAO VE XAC NHAN"})
    await push_dashboard_update()
    return {"ok": True, "gate": body.gate}


@app.post("/api/gate/close/{gate}")
async def close_gate(gate: Literal["in", "out"]) -> dict[str, Any]:
    state.gate_barrier[gate] = "closed"
    publish_mqtt(f"parking/gate/{gate}/cmd", {"open": False})
    await push_dashboard_update()
    return {"ok": True, "gate": gate}


@app.post("/api/slots/update")
async def update_slots(body: SlotsUpdateIn) -> dict[str, Any]:
    now_iso = datetime.now().isoformat(timespec="seconds")
    with db_session() as conn:
        for item in body.slots:
            execute_sql(
                conn,
                "UPDATE parking_slots SET status = %s, distance_cm = %s, updated_at = %s WHERE slot_id = %s",
                (item.status, item.distance_cm, now_iso, item.slot_id),
            )
    await push_dashboard_update()
    return {"ok": True}


@app.post("/api/lighting/update")
async def update_lighting(body: LightingUpdateIn) -> dict[str, Any]:
    if body.pwm_percent == 0:
        label = "Ban ngày (Tắt)"
    elif body.pwm_percent <= 35:
        label = f"Đêm khuya vắng xe (Dimming {body.pwm_percent}%)"
    else:
        label = f"Trời tối có xe (Sáng {body.pwm_percent}%)"

    state.lighting = {"lux": body.lux, "pwm_percent": body.pwm_percent, "mode": body.mode, "label": label}
    publish_mqtt("parking/lighting/cmd", {"pwm_percent": body.pwm_percent})
    await push_dashboard_update()
    return {"ok": True, "lighting": state.lighting}


@app.get("/api/sessions/search")
async def search_sessions(q: str = Query(default="")) -> dict[str, Any]:
    term = f"%{q.strip()}%"
    with db_session() as conn:
        rows = query_all(
            conn,
            """
            SELECT * FROM parking_sessions
            WHERE plate_in LIKE %s OR plate_out LIKE %s OR rfid_uid LIKE %s
            ORDER BY id DESC LIMIT 30
            """,
            (term, term, term),
        )
    return {"items": rows}


@app.post("/api/cards/{rfid_uid}/toggle-lock")
async def toggle_card_lock(rfid_uid: str) -> dict[str, Any]:
    with db_session() as conn:
        card = query_one(conn, "SELECT * FROM cards WHERE rfid_uid = %s", (rfid_uid,))
        if card is None:
            raise HTTPException(status_code=404, detail="Không tìm thấy thẻ")
        new_state = 0 if card["is_locked"] else 1
        execute_sql(conn, "UPDATE cards SET is_locked = %s WHERE rfid_uid = %s", (new_state, rfid_uid))
        execute_sql(conn, "UPDATE members SET is_locked = %s WHERE rfid_uid = %s", (new_state, rfid_uid))

    action_text = "KHÓA" if new_state else "MỞ KHÓA"
    add_log("CARD", f"Đã {action_text} thẻ từ xa: {rfid_uid}", "warning" if new_state else "info")
    await push_dashboard_update()
    return {"ok": True, "rfid_uid": rfid_uid, "is_locked": bool(new_state)}


@app.get("/api/member/{student_id}")
async def get_member_profile(student_id: str) -> dict[str, Any]:
    with db_session() as conn:
        member = query_one(conn, "SELECT * FROM members WHERE student_id = %s", (student_id,))
        if member is None:
            raise HTTPException(status_code=404, detail="Không tìm thấy mã số sinh viên / cán bộ")
        sessions = query_all(
            conn,
            "SELECT * FROM parking_sessions WHERE rfid_uid = %s ORDER BY id DESC LIMIT 15",
            (member["rfid_uid"],),
        )
        txs = query_all(
            conn,
            "SELECT * FROM transactions WHERE student_id = %s ORDER BY id DESC LIMIT 15",
            (student_id,),
        )
        slots = query_all(conn, "SELECT * FROM parking_slots ORDER BY slot_id")

    empty_count = sum(1 for s in slots if s["status"] == "empty")
    return {
        "member": member,
        "empty_count": empty_count,
        "total_slots": len(slots),
        "slots": slots,
        "sessions": sessions,
        "transactions": txs,
    }


@app.post("/api/member/topup")
async def topup_member_wallet(body: TopupIn) -> dict[str, Any]:
    now_iso = datetime.now().isoformat(timespec="seconds")
    with db_session() as conn:
        member = query_one(conn, "SELECT * FROM members WHERE student_id = %s", (body.student_id,))
        if member is None:
            raise HTTPException(status_code=404, detail="Không tìm thấy thành viên")
        execute_sql(conn, "UPDATE members SET balance = balance + %s WHERE student_id = %s", (body.amount, body.student_id))
        execute_sql(
            conn,
            "INSERT INTO transactions (student_id, rfid_uid, tx_type, amount, description, created_at) VALUES (%s, %s, 'topup', %s, %s, %s)",
            (body.student_id, member["rfid_uid"], body.amount, "Nạp tiền ví thành viên (Mô phỏng)", now_iso),
        )
        updated = query_one(conn, "SELECT balance FROM members WHERE student_id = %s", (body.student_id,))

    add_log("WALLET", f"Thành viên {body.student_id} nạp +{body.amount:,}đ")
    await push_dashboard_update()
    return {"ok": True, "new_balance": updated["balance"]}


if __name__ == "__main__":
    import uvicorn

    uvicorn.run("ung_dung_chinh:app", host="0.0.0.0", port=8000, reload=True)
