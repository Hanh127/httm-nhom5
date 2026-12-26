"""Run with python backend/test_sprint2.py. Uses an isolated, disposable local MySQL schema."""
import unittest
from types import SimpleNamespace
from unittest.mock import Mock, patch
from uuid import uuid4

from fastapi import HTTPException
from fastapi.testclient import TestClient

import app
import database as db


class Sprint2(unittest.TestCase):
    def setUp(self):
        self.assertIn(db.MYSQL_HOST, ("localhost", "127.0.0.1", "::1"))
        name = "parking_test_" + uuid4().hex
        root = db.get_connection(False)
        self.addCleanup(root.close)
        db.execute_sql(root, f"CREATE DATABASE {name} CHARACTER SET utf8mb4")
        self.addCleanup(db.execute_sql, root, f"DROP DATABASE {name}")
        self.enterContext(patch.object(db, "MYSQL_DB", name))
        with db.db_session() as conn:
            schema = (db.BASE_DIR / "schema.sql").read_text(encoding="utf8")
            for stmt in schema.split(";"):
                if stmt.strip().startswith("CREATE TABLE"):
                    db.execute_sql(conn, stmt)
            db.execute_sql(conn, "INSERT INTO parking_slots(slot_id) VALUES (1),(2),(3),(4)")
            for n in range(6):
                db.execute_sql(conn, "INSERT INTO cards(rfid_uid,label) VALUES (%s,'Guest')", (f"G{n}",))
        self.ai = Mock()
        self.enterContext(patch.object(app, "_hmi_ai", self.ai))
        self.frame = SimpleNamespace(plate_number="61A12345", vehicle_type="oto")
        self.ai.confirm_gate_plate.return_value = self.frame
        # Do not start the production lifespan or seed any real data.
        self.client = TestClient(app.app)
        self.addCleanup(self.client.close)
        self.login = dict(student_id="SV001", password="test123")
        self.post("customer/register", **self.login, full_name="Test Member",
                  registered_plate="61A-123.45", rfid_uid="ABC")

    def post(self, path, expected=200, **body):
        r = self.client.post("/api/" + path, json=body)
        self.assertEqual(r.status_code, expected, r.text)
        return r.json()

    def scan(self, gate="VAO", uid="ABC", expected=200):
        return self.post("hmi/nfc-scan", expected, rfid_uid=uid, gate=gate, entry_visit=1, entry_scan=1)

    def ack(self, result, accepted=True, expected=200):
        action = result["action"]
        return self.post(f"hmi/{action}-outcome", expected, token=result[action+"_token"], accepted=accepted)

    def profile(self):
        return self.post("customer/login", **self.login)

    def test_member_round_trip(self):
        for method in ("bank_transfer", "momo", "credit_card"):
            body = dict(self.login, amount=10000, request_id=str(uuid4()), payment_method=method)
            self.post("customer/topup/simulate", **body)
            self.post("customer/topup/simulate", **body)
        self.assertEqual(self.profile()["member"]["balance"], 30000)
        entry = self.scan()
        self.ack(entry)
        self.ack(entry)
        self.scan(expected=409)
        self.frame.plate_number = "51B99999"
        self.scan("RA", expected=403)
        self.assertEqual(self.ai.confirm_gate_plate.call_args.args[0], "RA")
        self.assertTrue(any(x["level"] == "danger" for x in self.client.get("/api/admin/logs").json()))
        self.frame.plate_number = "61A12345"
        out = self.scan("RA")
        self.assertEqual(out["payment_method"], "wallet")
        rows = self.client.get("/api/admin/sessions?status=exit_pending&q=61A-123.45").json()
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["status"], "exit_pending")
        self.assertFalse({"entry_token", "exit_token"}.intersection(rows[0]))
        self.scan("RA", expected=409)
        self.ack(out, False)
        self.assertEqual(self.profile()["member"]["balance"], 30000)
        out = self.scan("RA")
        self.ack(out)
        self.ack(out)
        self.scan("RA", expected=404)
        user = self.profile()
        self.assertEqual(user["member"]["balance"], 20000)
        self.assertEqual(len(user["transactions"]), 4)
        self.assertEqual(user["sessions"][0]["status"], "completed")

    def test_denials(self):
        self.post("customer/login", 401, student_id="SV001", password="badpass")
        self.post("hmi/nfc-scan", 409, rfid_uid="ABC")
        self.scan(uid="unknown", expected=404)
        self.post("customer/lock-card", **self.login, locked=True)
        self.scan(expected=403)
        self.post("customer/lock-card", **self.login, locked=False)
        self.frame.plate_number = "51B99999"
        self.scan(expected=403)
        self.frame.plate_number = "61A12345"
        self.post("hmi/slots", slots=[dict(slot_id=i, status="occupied") for i in range(1,5)])
        self.scan(expected=409)
        self.post("hmi/slots", slots=[dict(slot_id=1, status="empty")])
        self.ai.require_overview_space.side_effect = HTTPException(409, "full")
        self.scan(expected=409)
        self.ai.require_overview_space.side_effect = None
        self.ai.confirm_gate_plate.side_effect = HTTPException(503, "offline")
        self.scan(expected=503)

    def test_guest_capacity_cash(self):
        self.ack(self.scan(uid="G0"), False)
        for n in range(4):
            self.frame.plate_number = f"61A0000{n}"
            self.ack(self.scan(uid=f"G{n}"))
        self.frame.plate_number = "61A11111"
        self.scan(uid="G5", expected=409)
        self.frame.plate_number = "61A00000"
        out = self.scan("RA", "G0")
        self.assertEqual(out["payment_method"], "cash")
        stats = self.client.get("/api/admin/overview").json()
        self.assertEqual(stats["total_revenue"], 0)
        self.assertEqual(stats["vehicle_breakdown"][0]["revenue"], 0)
        self.assertEqual(stats["today_entries"], 4)
        self.ack(out)
        self.ack(out)
        self.assertEqual(self.client.get("/api/admin/overview").json()["total_revenue"], 10000)

    def test_sync(self):
        slots = [dict(slot_id=i+1, status=v) for i, v in enumerate(("occupied","empty","error","misaligned"))]
        self.post("hmi/slots", slots=slots)
        self.assertEqual(self.client.get("/api/customer/slots").json()["empty"], 1)
        for view in ("slots", "sessions", "members", "transactions", "logs", "overview"):
            self.assertEqual(self.client.get("/api/admin/" + view).status_code, 200)

    def test_direct_gate(self):
        self.post("gate/entry", rfid_uid="ABC", plate_in="61A12345")
        self.post("gate/entry", 409, rfid_uid="ABC", plate_in="61A12345")
        self.post("gate/exit", 403, rfid_uid="ABC", plate_out="51A12345")
        self.post("gate/exit", 409, rfid_uid="ABC", plate_out="61A12345", payment_method="wallet")
        self.post("gate/exit", rfid_uid="ABC", plate_out="61A12345")
        self.post("gate/exit", 404, rfid_uid="ABC", plate_out="61A12345")


class CameraLogic(unittest.TestCase):
    def test_two_consecutive_plates(self):
        ai = app._hmi_ai
        import numpy as np
        slot = ai.CameraSlot(1, capture=Mock(), running=True, latest_frame_at=10.2,
                             latest_frame=np.zeros((80, 80, 3), dtype=np.uint8))
        def recognize(frame):
            slot.latest_frame_at += 0.2
            return SimpleNamespace(plate_number=next(plates), vehicle_type="oto", plate_conf=.9,
                                   vehicle_bbox=(0, 0, 70, 70), plate_bbox=(10, 10, 24, 20)), frame

        plates = iter(["61A11111", "61A22222", None, "61A22222", "61A22222"])
        with patch.object(ai, "_get_slot", return_value=slot), patch.object(ai, "recognize_frame", side_effect=recognize) as infer, patch.object(ai, "time") as clock:
            clock.monotonic.side_effect = lambda: slot.latest_frame_at
            self.assertEqual(ai.confirm_gate_plate("VAO", 10).plate_number, "61A22222")
            self.assertEqual(infer.call_count, 5)
            with self.assertRaises(HTTPException):
                ai.confirm_gate_plate("RA", 10)

    def test_crossed_slots(self):
        check = app._hmi_ai.crossed_slots
        bays = [(0,0,100,140), (110,0,210,140), (220,0,320,140)]
        self.assertEqual(check((75,10,135,130), bays), [0,1])
        for box in [(10,10,90,130), (0,0,320,140), (75,150,135,200), (80,10,115,120)]:
            self.assertEqual(check(box, bays), [])

    def test_overview(self):
        ai = app._hmi_ai
        slot = ai.CameraSlot(2, running=True, latest_frame_at=8, latest_frame=object(),
                             latest_result={"updated_at": 10, "empty_count": 1})
        with patch.object(ai, "_get_slot", return_value=slot), patch.object(ai, "time") as clock:
            clock.monotonic.return_value = clock.time.return_value = 10
            with self.assertRaises(HTTPException):
                ai.require_overview_space()
            slot.latest_frame_at = 10
            ai.require_overview_space()
            slot.latest_result["empty_count"] = 0
            with self.assertRaises(HTTPException):
                ai.require_overview_space()


if __name__ == "__main__":
    unittest.main(verbosity=2)
