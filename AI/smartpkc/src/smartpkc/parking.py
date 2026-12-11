import sqlite3
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from uuid import uuid4

from .vision import normalize_plate


CAPACITY = 4


def timestamp():
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


class Parking:
    def __init__(self, database, cameras=(), demo=False):
        self.lock = threading.RLock()
        self.db = sqlite3.connect(database, check_same_thread=False)
        self.db.row_factory = sqlite3.Row
        self.db.executescript("""
            CREATE TABLE IF NOT EXISTS vehicles (
                plate TEXT PRIMARY KEY, owner TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS visits (
                id TEXT PRIMARY KEY, lane INTEGER NOT NULL, created TEXT NOT NULL,
                state TEXT NOT NULL, plate TEXT, note TEXT NOT NULL, paid_at TEXT
            );
            CREATE TABLE IF NOT EXISTS sessions (
                id TEXT PRIMARY KEY, plate TEXT NOT NULL, entered TEXT NOT NULL,
                departed TEXT, exit_visit TEXT UNIQUE
            );
            CREATE UNIQUE INDEX IF NOT EXISTS one_active_plate
                ON sessions (plate) WHERE departed IS NULL;
        """)
        if "paid_at" not in {column["name"] for column in self.db.execute("PRAGMA table_info(visits)")}:
            with self.db:
                self.db.execute("ALTER TABLE visits ADD COLUMN paid_at TEXT")
        self.cameras = cameras
        self.camera_roles = [getattr(camera, "role", role)
                             for camera, role in zip(cameras, ("entry", "exit"))]
        self.overview = next((camera.overview for camera in cameras if getattr(camera, "overview", None)), None)
        self.demo = demo
        self.demo_visits = [None, None]
        self.workers = [ThreadPoolExecutor(max_workers=1) for _ in cameras]
        self.tasks = [None, None]
        self.status = None
        self.status_at = None
        self.sender = lambda line: False
        self.last_sent = {}
        if demo:
            with self.db:
                self.db.executemany("INSERT OR IGNORE INTO vehicles VALUES (?, ?)", [
                    ("59X312345", "Xe mẫu của sinh viên"),
                    ("51F98765", "Xe mẫu của giảng viên"),
                ])
                self.db.execute("""
                    UPDATE visits SET state = 'canceled', note = 'Đã khởi động lại mô phỏng.'
                    WHERE state IN ('reading', 'review', 'payment', 'waiting', 'authorized')
                """)

    def disconnected(self):
        with self.lock:
            self.status_at = None
            self.last_sent.clear()

    def register(self, value, owner):
        plate = normalize_plate(value)
        if not plate or not 1 <= len(owner) <= 60:
            raise ValueError("Nhập biển số hợp lệ và tên từ 1 đến 60 ký tự.")
        with self.lock, self.db:
            self.db.execute("""
                INSERT INTO vehicles VALUES (?, ?)
                ON CONFLICT(plate) DO UPDATE SET owner=excluded.owner
            """, (plate, owner))
        return plate

    def active(self, plate):
        return self.db.execute(
            "SELECT id FROM sessions WHERE plate = ? AND departed IS NULL", (plate,)
        ).fetchone()

    def visit(self, visit):
        return self.db.execute("SELECT * FROM visits WHERE id = ?", (visit,)).fetchone()

    def set_state(self, visit, state, note, plate=None):
        with self.db:
            self.db.execute("""
                UPDATE visits SET state = ?, note = ?, plate = COALESCE(?, plate) WHERE id = ?
            """, (state, note, plate, visit))

    def arrive(self, lane, visit):
        if self.visit(visit):
            return
        read_camera = lane < len(self.cameras) and self.camera_roles[lane] != "overview"
        if lane == 0:
            state = "reading" if read_camera or self.demo else "review"
            note = "Đang nhận diện xe và biển số" if state == "reading" else "Chưa kết nối camera cổng vào."
        else:
            state = "reading" if read_camera else "payment"
            note = ("Đang đọc biển số cổng ra" if read_camera
                    else "Nhập biển của phiên gửi và xác nhận thanh toán mô phỏng.")
        with self.db:
            self.db.execute("INSERT INTO visits (id, lane, created, state, note) VALUES (?, ?, ?, ?, ?)",
                            (visit, lane, timestamp(), state, note))
        if read_camera and not self.demo:
            self.tasks[lane] = self.workers[lane].submit(self.scan, lane, visit)

    def scan(self, lane, visit):
        with self.lock:
            if self.visit(visit)["state"] != "reading":
                return
        error = "Chưa xác nhận được cả xe và biển số. Cho xe rời làn rồi thử lại."
        try:
            seen = self.cameras[lane].read_plate()
            plate = normalize_plate(seen) if seen else None
        except Exception:
            error = "Camera chưa trả được kết quả. Kiểm tra camera rồi thử lại."
            plate = None
        with self.lock:
            if self.visit(visit)["state"] != "reading":
                return
            if lane == 1:
                self.set_state(visit, "payment", "Xác nhận biển và thanh toán mô phỏng.", plate)
            elif plate:
                self.identify_entry(visit, plate)
            else:
                self.set_state(visit, "review", error)

    def identify_entry(self, visit, plate):
        if self.active(plate):
            self.set_state(visit, "review", "Biển số này đã có phiên gửi đang mở.", plate)
            return
        self.set_state(visit, "waiting", "Camera đã xác nhận xe và biển số.", plate)
        self.try_open(0, visit)

    def confirm_payment(self, visit, value):
        plate = normalize_plate(value)
        if not plate:
            raise ValueError("Biển số chưa đúng định dạng.")
        with self.lock:
            row = self.visit(visit)
            if not row or row["lane"] != 1:
                raise ValueError("Chọn lượt xe đang chờ thanh toán ở cổng ra.")
            gate = self.current_gate(1)
            if not gate or gate["visit"] != visit or not gate.get("det") or gate.get("man"):
                raise ValueError("Cần có xe tại cổng ra và ESP32 đang kết nối.")
            if row["paid_at"] and row["plate"] == plate and row["state"] in ("waiting", "authorized"):
                return
            if row["state"] != "payment":
                raise ValueError("Lượt xe này không còn chờ thanh toán.")
            if not self.active(plate):
                raise ValueError("Không tìm thấy phiên gửi đang mở cho biển số này.")
            with self.db:
                self.db.execute("""
                    UPDATE visits SET state = 'waiting', plate = ?, paid_at = ?, note = ?
                    WHERE id = ?
                """, (plate, timestamp(), "Đã xác nhận thanh toán mô phỏng, đang chờ mở cổng.", visit))
            self.try_open(1, visit)

    def active_count(self):
        return self.db.execute("SELECT COUNT(*) FROM sessions WHERE departed IS NULL").fetchone()[0]

    def fresh(self):
        return self.status_at is not None and time.monotonic() - self.status_at <= 4

    def current_gate(self, lane):
        if self.demo:
            visit = self.demo_visits[lane]
            return {"visit": visit, "det": bool(visit), "ln": True}
        return self.status["g"][lane] if self.fresh() else None

    def try_open(self, lane, visit):
        row = self.visit(visit)
        if row["state"] != "waiting" or not row["plate"] or (lane == 1 and not row["paid_at"]):
            return
        gate = self.current_gate(lane)
        if not gate:
            self.set_state(visit, "waiting", "Đang chờ kết nối ESP32")
            return
        if gate["visit"] != visit or not gate.get("det") or gate.get("man") or not gate.get("ln"):
            return
        if lane == 0 and self.active_count() >= CAPACITY:
            self.set_state(visit, "waiting", "Bãi đầy. Xe đang chờ chỗ trống.")
            return
        if self.demo:
            self.event("ACK", lane, visit)
        elif time.monotonic() - self.last_sent.get(visit, 0) >= 1:
            self.last_sent[visit] = time.monotonic()
            command = "ENTRY_OK" if lane == 0 else "PAYMENT_OK"
            self.sender(f"{command},{visit},{row['plate']}")

    def event(self, event, lane, visit):
        with self.lock:
            if event == "ARRIVE":
                self.arrive(lane, visit)
                return
            row = self.visit(visit)
            if not row or row["lane"] != lane or row["state"] in ("completed", "canceled"):
                return
            can_pass = row["state"] in ("waiting", "authorized") and row["plate"] and (
                lane == 0 or row["paid_at"])
            if event == "ACK" and can_pass and row["state"] == "waiting":
                note = ("Camera đã xác nhận, đang chờ xe qua" if lane == 0
                        else "Đã thanh toán mô phỏng, đang chờ xe qua")
                self.set_state(visit, "authorized", note)
            elif event == "CANCEL":
                self.set_state(visit, "canceled", "Lượt kết thúc khi chưa xác nhận xe qua.")
                self.last_sent.pop(visit, None)
            elif event == "PASS" and can_pass:
                self.complete(row)
                self.last_sent.pop(visit, None)

    def complete(self, row):
        visit, plate = row["id"], row["plate"]
        with self.db:
            if row["lane"] == 0:
                cursor = self.db.execute("""
                    INSERT OR IGNORE INTO sessions (id, plate, entered) VALUES (?, ?, ?)
                """, (visit, plate, timestamp()))
            else:
                cursor = self.db.execute("""
                    UPDATE sessions SET departed = ?, exit_visit = ?
                    WHERE plate = ? AND departed IS NULL
                """, (timestamp(), visit, plate))
            state = "completed" if cursor.rowcount else "canceled"
            note = "Đã ghi nhận xe qua cổng" if cursor.rowcount else "Phiên gửi đã thay đổi."
            self.db.execute("UPDATE visits SET state = ?, note = ? WHERE id = ?",
                            (state, note, visit))

    def telemetry(self, data):
        with self.lock:
            self.status = data
            self.status_at = time.monotonic()
            for lane, gate in enumerate(data["g"]):
                live = gate["visit"]
                if gate.get("passed"):
                    self.event("PASS", lane, gate["passed"])
                terminal = gate.get("last")
                if terminal and gate.get("result") in ("PASS", "CANCEL"):
                    self.event(gate["result"], lane, terminal)
                outstanding = self.db.execute("""
                    SELECT id FROM visits WHERE lane = ? AND id != ?
                    AND state IN ('reading', 'review', 'payment', 'waiting', 'authorized')
                """, (lane, live)).fetchall()
                for row in outstanding:
                    self.event("CANCEL", lane, row["id"])
                if live:
                    row = self.visit(live)
                    if row is None:
                        self.arrive(lane, live)
                    elif row["state"] == "reading" and self.tasks[lane] is None and lane < len(self.workers):
                        self.tasks[lane] = self.workers[lane].submit(self.scan, lane, live)
                    if gate.get("auth"):
                        self.event("ACK", lane, live)
                    else:
                        self.try_open(lane, live)

    def demo_arrival(self, lane, value):
        with self.lock:
            if self.demo_visits[lane]:
                raise ValueError("Làn đang có xe. Hãy xử lý lượt hiện tại trước.")
            visit = "demo-" + uuid4().hex
            self.demo_visits[lane] = visit
            self.event("ARRIVE", lane, visit)
            plate = normalize_plate(value)
            if lane == 0:
                self.identify_entry(visit, plate)
            else:
                self.set_state(visit, "payment", "Xác nhận thanh toán mô phỏng.", plate)

    def demo_finish(self, lane, passed):
        with self.lock:
            visit = self.demo_visits[lane]
            if not visit or (passed and self.visit(visit)["state"] != "authorized"):
                raise ValueError("Cần có lượt được xác thực trước khi cho xe qua.")
            self.event("PASS" if passed else "CANCEL", lane, visit)
            self.demo_visits[lane] = None
            if self.demo_visits[0]:
                self.try_open(0, self.demo_visits[0])

    def snapshot(self, admin=False):
        with self.lock:
            active = self.active_count()
            online = self.demo or self.fresh()
            if self.demo:
                gates = []
                for visit in self.demo_visits:
                    row = self.visit(visit) if visit else None
                    gates.append({"visit": visit, "det": bool(visit), "ln": True,
                                  "open": bool(row and row["state"] == "authorized")})
                slots = [{"o": i < active, "f": "GOOD" if i < active else "EMPTY"}
                         for i in range(CAPACITY)]
                free = max(0, CAPACITY - active)
            elif online:
                gates, slots, free = (self.status[key] for key in ("g", "s", "free"))
            else:
                gates, slots, free = [{}, {}], [{} for _ in range(CAPACITY)], None
            occupied = self.overview.diagnostics()["occupied"] if self.overview else None
            use_camera = not self.demo and occupied is not None and any(value is not None for value in occupied)
            if use_camera:
                slots = [{"o": value, "f": "OCCUPIED" if value else "EMPTY" if value is False else None}
                         for value in occupied]
                free = occupied.count(False) if None not in occupied else None
            state = {"demo": self.demo, "online": online, "free": free,
                     "slots": [
                         {"o": slot.get("o"), "e": slot.get("e"),
                          "f": "ERROR" if slot.get("w") in ("OFF", "NOSRC") else slot.get("f")}
                         for slot in slots
                     ]}
            if use_camera:
                state["slot_source"] = "camera"
            if admin:
                state["camera_roles"] = self.camera_roles
                state["gates"] = []
                for gate in gates:
                    row = self.visit(gate["visit"]) if gate.get("visit") else None
                    state["gates"].append({**gate, "current": dict(row) if row else None})
                for key, query in {
                    "sessions": "SELECT * FROM sessions ORDER BY departed IS NULL DESC, entered DESC, rowid DESC LIMIT 100",
                    "vehicles": "SELECT * FROM vehicles ORDER BY plate",
                    "visits": "SELECT * FROM visits ORDER BY rowid DESC LIMIT 20",
                }.items():
                    state[key] = [dict(row) for row in self.db.execute(query)]
                state["active"] = active
            return state
