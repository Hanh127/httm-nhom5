import json
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Event

import cv2
import numpy as np
from types import SimpleNamespace

from smartpkc.__main__ import create_app
from smartpkc.automatic import AutomaticReader, Detectors, EntryDetectors, PlateFrame, roi_box
from smartpkc.dataset import Dataset
from smartpkc.overview import OverviewReader
from smartpkc.plate_text_reader import parse_lines
from smartpkc.parking import Parking
from smartpkc.transport import SerialBridge
from smartpkc.vision import OCRCamera, normalize_plate


class DemoFlow(unittest.TestCase):
    def setUp(self):
        self.parking = Parking(":memory:", demo=True)
        self.addCleanup(self.parking.db.close)
        self.client = create_app(self.parking).test_client()

    def action(self, lane, action, plate="", status=200):
        response = self.client.post("/api/admin/demo", json=dict(lane=lane, action=action, plate=plate))
        self.assertEqual(status, response.status_code, response.get_data(as_text=True))

    def status(self):
        return self.client.get("/api/admin/status").get_json()

    def pay(self, visit, plate, status=200):
        response = self.client.post("/api/admin/payment", json={"visit": visit, "plate": plate})
        self.assertEqual(status, response.status_code, response.get_data(as_text=True))

    def test_entry_pass_exit_and_public_data(self):
        self.action(0, "arrive", "59-X3 123.45")
        self.assertEqual("authorized", self.status()["gates"][0]["current"]["state"])
        self.assertEqual(4, self.status()["free"])
        self.action(0, "pass")
        self.action(0, "pass", status=400)
        self.assertEqual(3, self.status()["free"])
        self.action(0, "arrive", "59X312345")
        self.assertEqual("review", self.status()["gates"][0]["current"]["state"])
        self.action(0, "cancel")
        self.action(1, "arrive", "59X312345")
        exit_visit = self.status()["gates"][1]["current"]
        self.assertEqual("payment", exit_visit["state"])
        self.action(1, "pass", status=400)
        self.pay(exit_visit["id"], "51F98765", status=400)
        self.pay(exit_visit["id"], "59-X3 123.45")
        self.pay(exit_visit["id"], "59X312345")
        paid = self.status()["gates"][1]["current"]
        self.assertIsNotNone(paid["paid_at"])
        self.assertEqual("authorized", paid["state"])
        self.assertEqual(1, self.status()["active"])
        self.action(1, "pass")
        state = self.status()
        self.assertEqual(4, state["free"])
        self.assertEqual(1, len(state["sessions"]))
        self.assertIsNotNone(state["sessions"][0]["departed"])
        self.pay(exit_visit["id"], "59X312345", status=400)
        public = self.client.get("/api/status")
        self.assertEqual({"demo", "online", "free", "slots"}, set(public.get_json()))
        self.assertEqual("no-store", public.headers["Cache-Control"])

    def test_full_waits_until_exit_and_camera_can_admit_an_unregistered_plate(self):
        for plate in ("51F12341", "51F12342", "51F12343", "51F12344"):
            self.action(0, "arrive", plate)
            attempt = self.status()["gates"][0]["current"]
            self.assertEqual("authorized", attempt["state"])
            self.action(0, "pass")
        self.action(0, "arrive", "59X312345")
        self.assertEqual("waiting", self.status()["gates"][0]["current"]["state"])
        self.action(0, "pass", status=400)
        self.action(1, "arrive", "51F12341")
        exit_visit = self.status()["gates"][1]["current"]
        self.pay(exit_visit["id"], "51F12341")
        self.action(1, "pass")
        self.assertEqual("authorized", self.status()["gates"][0]["current"]["state"])

    def test_interfaces_and_admin_boundary(self):
        for route in ("/web", "/app/", "/app/sw.js", "/assets/manifest.webmanifest",
                      "/assets/icon-192.png", "/assets/icon-512.png"):
            with self.client.get(route) as response:
                self.assertEqual(200, response.status_code, route)
        lan = {"REMOTE_ADDR": "192.168.0.20"}
        self.assertEqual(403, self.client.get("/api/admin/status", environ_overrides=lan).status_code)
        self.assertEqual(403, self.client.post("/api/admin/payment", json={}, environ_overrides=lan).status_code)
        self.assertEqual(200, self.client.get("/api/status", environ_overrides=lan).status_code)
        self.assertEqual(403, self.client.post("/api/admin/demo", json={},
                                              headers={"Origin": "https://other.invalid"}).status_code)


class Camera:
    def __init__(self, plate):
        self.plate = plate
        self.source = 0

    def read_plate(self):
        return self.plate

    def diagnostics(self):
        return {"online": True, "width": 640, "height": 480, "fps": 30, "age_ms": 10}


class SerialFlow(unittest.TestCase):
    def setUp(self):
        self.parking = Parking(":memory:", [Camera("59X312345"), Camera(None)])
        self.addCleanup(self.parking.db.close)
        for worker in self.parking.workers:
            self.addCleanup(worker.shutdown)
        self.parking.register("59-X3 123.45", "Sinh viên")
        self.commands = []
        self.parking.sender = self.commands.append
        self.bridge = SerialBridge("COM-test", self.parking)

    def send_status(self, first=None, second=None, free=4):
        gates = [{"visit": "", "det": 0, "ln": 1} for _ in range(2)]
        for gate, extra in zip(gates, (first, second)):
            gate.update(extra or {})
        self.bridge.receive("ST," + json.dumps({"free": free, "s": [{}, {}, {}, {}], "g": gates}))

    def test_camera_two_lanes_reconnect_and_idempotent_pass(self):
        self.assertIsNone(self.parking.snapshot()["free"])
        self.bridge.receive("ARRIVE,0,ab12-1")
        self.parking.tasks[0].result(timeout=2)
        self.assertEqual([], self.commands)
        self.send_status({"visit": "ab12-1", "det": 1}, free=0)
        self.assertEqual(["ENTRY_OK,ab12-1,59X312345"], self.commands)
        self.bridge.receive("ACK,1,ab12-1")
        self.assertEqual("waiting", self.parking.visit("ab12-1")["state"])
        self.bridge.receive("ACK,0,ab12-1")
        self.assertEqual("authorized", self.parking.visit("ab12-1")["state"])
        self.parking.disconnected()
        self.send_status({"passed": "ab12-1", "last": "ab12-2", "result": "CANCEL"}, free=3)
        self.bridge.receive("PASS,0,ab12-1")
        self.assertEqual(1, self.parking.active_count())
        self.bridge.receive("ARRIVE,1,ab12-3")
        self.parking.tasks[1].result(timeout=2)
        self.assertEqual("payment", self.parking.visit("ab12-3")["state"])
        self.send_status(second={"visit": "ab12-3", "det": 1}, free=0)
        self.bridge.receive("ACK,1,ab12-3")
        self.bridge.receive("PASS,1,ab12-3")
        self.assertEqual(1, self.parking.active_count())
        self.assertEqual(["ENTRY_OK,ab12-1,59X312345"], self.commands)
        self.parking.confirm_payment("ab12-3", "59-X3 123.45")
        self.assertIn("PAYMENT_OK,ab12-3,59X312345", self.commands)
        self.bridge.receive("PASS,1,ab12-3")
        self.assertEqual(0, self.parking.active_count())

    def test_rejected_or_abandoned_visit_cannot_record_a_session(self):
        self.parking.cameras[0].plate = None
        self.send_status({"visit": "ab12-4", "det": 1})
        self.parking.tasks[0].result(timeout=2)
        self.assertEqual("review", self.parking.visit("ab12-4")["state"])
        client = create_app(self.parking).test_client()
        response = client.post("/api/admin/payment", json={"visit": "ab12-4", "plate": "59X312345"})
        self.assertEqual(400, response.status_code)
        self.assertEqual([], self.commands)
        self.bridge.receive("CANCEL,0,ab12-4")
        self.bridge.receive("PASS,0,ab12-4")
        self.assertEqual("canceled", self.parking.visit("ab12-4")["state"])
        self.assertEqual(0, self.parking.active_count())

    def test_plate_format(self):
        self.assertEqual("59X312345", normalize_plate("59-X3\n123.45"))
        self.assertIsNone(normalize_plate("59-??"))

    def test_diagnostics_reports_serial_and_ocr_without_starting_a_visit(self):
        self.send_status(first={"det": 1}, free=2)
        client = create_app(self.parking).test_client()
        route = "/api/admin/diagnostics"
        status = client.get(route).get_json()
        self.assertEqual(2, status["esp"]["free"])
        self.assertEqual(1, status["esp"]["gates"][0]["det"])
        self.assertEqual(4, len(status["esp"]["slots"]))
        self.assertEqual(30, status["cameras"][0]["fps"])
        result = client.post("/api/admin/cameras/0/ocr", json={}).get_json()
        self.assertEqual("59X312345", result["plate"])
        self.assertEqual(result, client.get(route).get_json()["cameras"][0]["test"])
        self.assertEqual([], self.commands)

    def test_overview_camera_keeps_exit_waiting_for_web_payment(self):
        self.parking.camera_roles[1] = "overview"
        self.bridge.receive("ARRIVE,1,ab12-8")
        self.assertIsNone(self.parking.tasks[1])
        self.assertEqual("payment", self.parking.visit("ab12-8")["state"])
        client = create_app(self.parking).test_client()
        response = client.post("/api/admin/cameras/1/ocr", json={})
        self.assertEqual(400, response.status_code)
        self.assertEqual([], self.commands)


class CameraFlow(unittest.TestCase):
    def test_zoom_preserves_stop_zone_coordinates(self):
        camera = OCRCamera(2, (.2, .25, .6, .65), "", zoom=1.25)
        frame = np.zeros((1080, 1920, 3), dtype=np.uint8)
        frame[189, 192] = (10, 20, 30)
        zoomed = camera.zoom_frame(frame)
        self.assertEqual((864, 1536, 3), zoomed.shape)
        np.testing.assert_array_equal(zoomed[0, 0], (10, 20, 30))
        self.assertEqual((192, 81, 1344, 783), roi_box(zoomed, camera.roi))

    def test_stream_yields_new_frames_and_releases_its_subscription(self):
        import time

        camera = OCRCamera(0, (.2, .25, .6, .65), "", role="overview")
        stream = camera.multipart_preview()
        stamp = time.monotonic()
        try:
            for index, level in enumerate((40, 180)):
                with camera.frames:
                    camera.latest = (stamp + index * 0.05, np.full((32, 48, 3), level, dtype=np.uint8))
                    camera.frames.notify_all()
                chunk = next(stream)
                jpeg = chunk.split(b"\r\n\r\n", 1)[1][:-2]
                self.assertIn(b"Content-Type: image/jpeg", chunk)
                img = cv2.imdecode(np.frombuffer(jpeg, dtype=np.uint8), cv2.IMREAD_COLOR)
                self.assertEqual(level, int(img[16, 24, 0]))
            self.assertEqual(1, camera.preview_clients)
        finally:
            stream.close()
            camera.stopped.set()
            with camera.frames:
                camera.frames.notify_all()
            camera.preview_worker.join(2)
        self.assertEqual(0, camera.preview_clients)

    def test_usb_requests_mjpeg_after_the_size_and_frame_rate(self):
        settings = []
        capture = SimpleNamespace(isOpened=lambda: True, set=lambda prop, value: settings.append((prop, value)))
        cv = SimpleNamespace(VideoCapture=lambda *_: capture, VideoWriter_fourcc=cv2.VideoWriter_fourcc,
                             CAP_PROP_FOURCC=cv2.CAP_PROP_FOURCC, CAP_PROP_FPS=cv2.CAP_PROP_FPS,
                             CAP_PROP_FRAME_WIDTH=cv2.CAP_PROP_FRAME_WIDTH,
                             CAP_PROP_FRAME_HEIGHT=cv2.CAP_PROP_FRAME_HEIGHT)
        camera = OCRCamera(3, (.2, .25, .6, .65), "", resolution=(1920, 1080))
        self.assertIs(camera.open_usb(cv, cv2.CAP_DSHOW), capture)
        self.assertEqual(settings, [(cv2.CAP_PROP_FRAME_WIDTH, 1920), (cv2.CAP_PROP_FRAME_HEIGHT, 1080),
                                    (cv2.CAP_PROP_FPS, 30), (cv2.CAP_PROP_FOURCC, cv2.VideoWriter_fourcc(*"MJPG"))])

    def test_preview_keeps_up_with_camera_during_recognition(self):
        import time

        camera = OCRCamera(3, (.2, .25, .6, .65), "")
        stamp = time.monotonic()
        old = np.zeros((1080, 1920, 3), dtype=np.uint8)
        fresh = np.full_like(old, 200)
        camera.latest = (stamp, fresh)
        camera.automatic = SimpleNamespace(view=lambda: (stamp - 1, old,
                                                          {"vehicle_box": None, "plate_box": None}))
        frame = cv2.imdecode(np.frombuffer(camera.preview(), dtype=np.uint8), cv2.IMREAD_COLOR)
        self.assertEqual((540, 960, 3), frame.shape)
        self.assertEqual(200, int(frame[270, 480, 0]))


class OverviewFlow(unittest.TestCase):
    def test_vehicle_centers_are_mapped_to_parking_slots(self):
        zones = [[(x, .20), (x + .20, .20), (x + .20, .60), (x, .60)]
                 for x in (0, .25, .50, .75)]
        reader = OverviewReader(None, zones, None, "cpu")
        frame = np.zeros((101, 201, 3), dtype=np.uint8)
        boxes = [(54, 30, 74, 52), (108, 33, 134, 51), (171, 20, 189, 55),
                 (11, 72, 27, 89)]
        occupied, parked = reader.locate(frame, boxes)
        self.assertEqual([False, True, True, True], occupied)
        self.assertEqual(boxes[:3], parked)

    def test_close_crop_can_recover_a_car_missed_in_the_full_frame(self):
        zones = [[(x, .20), (x + .20, .20), (x + .20, .60), (x, .60)]
                 for x in (0, .25, .50, .75)]
        reader = OverviewReader(None, zones, None, "cpu")
        frame = np.zeros((101, 201, 3), dtype=np.uint8)

        def prediction(boxes):
            return SimpleNamespace(boxes=SimpleNamespace(xyxy=np.asarray(boxes)))

        def predict(images, imgsz, **_options):
            if imgsz == 768:
                return [prediction([(108, 33, 134, 51), (171, 20, 189, 55)])]
            self.assertEqual(2, len(images))
            return [prediction([]), prediction([(4, 10, 24, 32)])]

        occupied, parked = reader.detect(SimpleNamespace(predict=predict), frame, [0])
        self.assertEqual([False, True, True, True], occupied)
        self.assertEqual((54, 30, 74, 52), parked[-1])

    def test_camera_slots_are_available_while_esp_is_disconnected(self):
        overview = SimpleNamespace(diagnostics=lambda: {"occupied": (False, True, True, True)})
        camera = SimpleNamespace(role="overview", overview=overview)
        parking = Parking(":memory:", [Camera(None), camera])
        self.addCleanup(parking.db.close)
        state = create_app(parking).test_client().get("/api/status").get_json()
        self.assertFalse(state["online"])
        self.assertEqual("camera", state["slot_source"])
        self.assertEqual(1, state["free"])
        self.assertEqual([False, True, True, True], [slot["o"] for slot in state["slots"]])


class AutomaticFlow(unittest.TestCase):
    def test_finished_read_rearms_for_a_different_plate_position(self):
        frame = np.zeros((100, 180, 3), dtype=np.uint8)
        text = "59X312345"
        vehicle, plate = ((25, 10, 90, 80), .9), ((45, 35, 75, 55), .95)
        camera = SimpleNamespace(role="entry", roi=(0, 0, 1, 1), stopped=Event(),
                                 read_crop=lambda *_: text)
        reader = AutomaticReader(camera, None)
        detectors = SimpleNamespace(cv2=cv2, detect=lambda *_: (vehicle, plate))
        for stamp in (1, 1.2, 2):
            result = reader.analyze(detectors, frame, stamp)
        self.assertEqual("59X312345", result["plate"])

        text = "62H323879"
        vehicle, plate = ((85, 10, 155, 80), .9), ((100, 35, 130, 55), .95)
        self.assertIsNone(reader.analyze(detectors, frame, 2.2)["plate"])
        reader.analyze(detectors, frame, 2.4)
        result = reader.analyze(detectors, frame, 3.2)
        self.assertEqual("62H323879", result["plate"])
        self.assertTrue(result["verified"])

    def test_entry_camera_requires_vehicle_associated_with_the_plate(self):
        frame = np.zeros((100, 180, 3), dtype=np.uint8)
        camera = SimpleNamespace(role="entry", roi=(0, 0, 1, 1), stopped=Event(),
                                 read_crop=lambda *_: "59X312345")
        reader = AutomaticReader(camera, None)
        plate = ((45, 35, 75, 55), .95)
        vehicle = (None, None)
        detectors = SimpleNamespace(cv2=cv2, detect=lambda *_: (vehicle, plate))
        for stamp in (1, 1.2, 2, 2.2, 3):
            self.assertFalse(reader.analyze(detectors, frame, stamp).get("verified"))
        vehicle = ((30, 20, 95, 80), .9)
        reader.requested_at = 4
        reader.analyze(detectors, frame, 4.1)
        result = reader.analyze(detectors, frame, 4.9)
        self.assertEqual("59X312345", result["plate"])
        self.assertTrue(result["verified"])

    def test_neural_ocr_uses_aligned_plate_rows_and_rejects_conflicting_text(self):
        def line(text, x, y, confidence=.99):
            return [[(x, y), (x + 50, y), (x + 50, y + 10), (x, y + 10)], text, confidence]

        prefix = line("62-C3", 40, 30)
        suffix = line("860.65", 36, 52)
        self.assertEqual("62C386065", parse_lines([suffix, line("POLICE", 20, 0), prefix], 120))
        self.assertIsNone(parse_lines([prefix, suffix, line("060.65", 36, 70)], 120))
        self.assertIsNone(parse_lines([prefix, line("860.65", 36, 52, .89)], 120))

    def test_vehicle_overlapping_stop_zone_with_center_above_it(self):
        frame = SimpleNamespace(shape=(100, 100, 3))
        vehicle = (30, 5, 75, 80)
        outside_lane = (0, 5, 20, 90)
        boxes = SimpleNamespace(xyxy=SimpleNamespace(tolist=lambda: [vehicle, outside_lane]),
                                conf=SimpleNamespace(tolist=lambda: [0.65, 0.95]))
        detectors = Detectors.__new__(Detectors)
        detectors.device = "cpu"
        detectors.vehicle_model = SimpleNamespace(predict=lambda *_args, **_kwargs: [SimpleNamespace(boxes=boxes)])
        self.assertEqual((vehicle, 0.65), detectors.locate_vehicle(frame, (0.3, 0.6, 0.5, 0.3)))

    def test_auto_scan_waits_for_stable_presence_and_rearms_when_clear(self):
        frame = np.zeros((80, 180, 3), dtype=np.uint8)
        calls = []
        camera = SimpleNamespace(roi=(0.2, 0.25, 0.6, 0.65), stopped=Event(),
                                 read_crop=lambda *_: calls.append(True) or "59X312345")
        plate, score = (45, 35, 75, 55), 0.32

        def locate_plate(_frame, _vehicle, region):
            self.assertEqual((36, 20, 144, 72), region)
            return plate, score

        detectors = SimpleNamespace(cv2=cv2, detect=lambda frame, roi: (
            (None, None), locate_plate(frame, None, roi_box(frame, roi))))
        reader = AutomaticReader(camera, None)
        self.assertEqual("idle", reader.analyze(detectors, frame, 1)["stage"])
        self.assertEqual("collecting", reader.analyze(detectors, frame, 1.3)["stage"])
        self.assertFalse(reader.analyze(detectors, frame, 2.1).get("verified", False))
        self.assertEqual(2, len(calls))
        score = 0.85
        self.assertEqual("collecting", reader.analyze(detectors, frame, 2.3)["stage"])
        result = reader.analyze(detectors, frame, 3.1)
        self.assertTrue(result["verified"])
        self.assertEqual("59X312345", result["plate"])
        self.assertEqual(4, len(calls))
        self.assertEqual("verified", reader.analyze(detectors, frame, 3.2)["stage"])
        self.assertEqual(4, len(calls))
        plate = None
        self.assertEqual("verified", reader.analyze(detectors, frame, 3.3)["stage"])
        self.assertEqual("idle", reader.analyze(detectors, frame, 4.65)["stage"])
        plate = (45, 35, 75, 55)
        self.assertEqual("idle", reader.analyze(detectors, frame, 4.7)["stage"])
        self.assertEqual("collecting", reader.analyze(detectors, frame, 4.9)["stage"])

    def test_reads_sharpest_samples_first_and_requires_agreement(self):
        inputs = []
        readings = iter(["59X312345", "59X312345", "59X312346", "59X312345"])
        camera = SimpleNamespace(stopped=Event(),
                                 read_crop=lambda _, crop, deadline: inputs.append(crop) or next(readings))
        reader = AutomaticReader(camera, None)
        batch = [PlateFrame(1, 1, "soft", True), PlateFrame(4, 2, "sharp", True),
                 PlateFrame(2, 3, "medium", True), PlateFrame(5, 4, "weak detection", False)]
        result = reader.read_batch(None, batch)
        self.assertEqual(["weak detection", "sharp", "medium", "soft"], inputs)
        self.assertEqual("59X312345", result["plate"])
        self.assertEqual(2, result["confirmed_at"])

    def test_sensor_request_gets_its_own_result(self):
        camera = SimpleNamespace(roi=(0, 0, 1, 1), stopped=Event(), read_crop=lambda *_: "59X312345")
        reader = AutomaticReader(camera, None)
        reader.requested_at = 2
        reader.finished = {"stage": "verified", "plate": "59X399999", "confirmed_at": 1}
        frame = np.zeros((80, 180, 3), dtype=np.uint8)
        detectors = SimpleNamespace(cv2=cv2, detect=lambda *_: ((None, None), ((45, 35, 75, 55), 0.8)))
        current = reader.analyze(detectors, frame, 2.1)
        self.assertEqual("collecting", current["stage"])
        self.assertIsNone(current["plate"])
        confirmed = reader.analyze(detectors, frame, 2.8)
        self.assertEqual(2, confirmed["request_at"])
        self.assertEqual("59X312345", confirmed["plate"])
        self.assertEqual(2, reader.analyze(detectors, frame, 3)["request_at"])

    def test_trained_model_requires_crop_agreement_before_confirming(self):
        values = {"wide": "62H323879", "tight": "62H323879", "wrong": "62H323079", "unclear": None}
        camera = SimpleNamespace(stopped=Event(), read_crop=lambda _, crop, deadline: values[crop])
        reader = AutomaticReader(camera, None, "entry.pt")
        frames = [PlateFrame(2, 1, "wide", True, "wrong", "wide"),
                  PlateFrame(1, 2, "wide", True, "unclear", "wide")]
        self.assertIsNone(reader.read_batch(None, frames))
        self.assertEqual([(2, "62H323879", True)], reader.votes)
        agreeing = PlateFrame(1, 3, "wide", True, "tight", "wide")
        self.assertIsNone(reader.read_batch(None, [agreeing]))
        reader.reset_scan()
        confirmed = reader.read_batch(None, [frames[1], agreeing])
        self.assertEqual("62H323879", confirmed["plate"])
        self.assertEqual(3, confirmed["confirmed_at"])

    def test_entry_model_picks_associated_plate_in_stop_zone(self):
        frame = np.zeros((100, 200, 3), dtype=np.uint8)
        car, plate = (43, 23, 100, 80), (56, 60, 90, 74)
        adjacent, outside = (133, 60, 158, 74), (20, 1, 38, 13)
        boxes = SimpleNamespace(
            xyxy=np.array([car, plate, adjacent, outside]),
            cls=np.array([0, 2, 2, 2]), conf=np.array([.8, .7, .90, .99]),
        )
        model = EntryDetectors.__new__(EntryDetectors)
        model.device = "cpu"
        model.model = SimpleNamespace(predict=lambda *_, **_kwargs: [SimpleNamespace(boxes=boxes)])
        model.vehicle_classes = {0, 1}
        model.plate_classes = {2}
        model.legacy = None
        detected_car, detected_plate = model.detect(frame, (.2, .2, .6, .7))
        self.assertEqual((car, .8), detected_car)
        self.assertEqual((plate, .7), detected_plate)


class DatasetFlow(unittest.TestCase):
    def test_review_uses_yolo_boxes_and_persists_without_editing_annotations(self):
        with TemporaryDirectory() as folder:
            root = Path(folder)
            dataset_dir = root / "images"
            dataset_dir.mkdir()
            (dataset_dir / "data.yaml").write_text("names: {2: bien_so}", encoding="utf-8")
            (dataset_dir / "sample.jpg").write_bytes(b"test-image")
            annotation = dataset_dir / "sample.txt"
            raw = "2 0.5 0.5 0.25 0.25\n2 0 0 1 1"
            annotation.write_text(raw, encoding="utf-8")
            saved = root / "reviews.json"
            dataset = Dataset(dataset_dir, saved)
            parking = Parking(":memory:", demo=True)
            self.addCleanup(parking.db.close)
            client = create_app(parking, dataset).test_client()
            with client.get("/labels") as page:
                self.assertEqual(200, page.status_code)
            remote = {"REMOTE_ADDR": "192.168.1.3"}
            self.assertEqual(403, client.get("/labels", environ_overrides=remote).status_code)
            self.assertEqual(403, client.get("/api/admin/dataset/0/image", environ_overrides=remote).status_code)
            response = client.get("/api/admin/dataset").get_json()["images"][0]
            self.assertEqual(0.375, response["boxes"][0]["left"])
            self.assertEqual(["Dòng 2 có lớp hoặc tọa độ không hợp lệ"], response["issues"])
            with client.get("/api/admin/dataset/0/image") as image:
                self.assertEqual(b"test-image", image.data)
            self.assertEqual(400, client.post("/api/admin/dataset/0/review", json={"status": []}).status_code)
            self.assertEqual(200, client.post("/api/admin/dataset/0/review", json={"status": "fix"}).status_code)
            self.assertEqual("fix", Dataset(dataset_dir, saved).list_images()[0]["review"])
            self.assertEqual(raw, annotation.read_text(encoding="utf-8"))

    def test_suggestions_remain_separate_until_valid_correction_is_saved(self):
        with TemporaryDirectory() as folder:
            root = Path(folder)
            dataset_dir = root / "images"
            dataset_dir.mkdir()
            (dataset_dir / "data.yaml").write_text("names: {2: bien_so}", encoding="utf-8")
            (dataset_dir / "sample.jpg").write_bytes(b"test-image")
            label_path = dataset_dir / "sample.txt"
            raw = "2 0.5 0.5 0.25 0.25\n"
            label_path.write_text(raw, encoding="utf-8")
            dataset = Dataset(dataset_dir, root / "reviews.json")
            suggestion = {"class": 2, "left": 0.2, "top": 0.3, "right": 0.4, "bottom": 0.6,
                          "name": "bien_so", "confidence": 0.85}
            labeler = SimpleNamespace(suggest=lambda *_: [suggestion])
            parking = Parking(":memory:", demo=True)
            self.addCleanup(parking.db.close)
            client = create_app(parking, dataset, labeler).test_client()
            url = "/api/admin/dataset/0"
            self.assertEqual([{"id": 2, "name": "bien_so"}], client.get("/api/admin/dataset").get_json()["classes"])
            self.assertEqual([suggestion], client.post(url + "/suggest", json={}).get_json()["boxes"])
            self.assertFalse(dataset.list_images()[0]["corrected"])
            self.assertEqual(400, client.post(url + "/labels", json={"boxes": [dict(suggestion, left=2)]}).status_code)
            self.assertFalse(dataset.list_images()[0]["corrected"])
            corrected = client.post(url + "/labels", json={"boxes": [suggestion]}).get_json()
            self.assertTrue(corrected["corrected"])
            self.assertAlmostEqual(0.2, corrected["boxes"][0]["left"])
            self.assertAlmostEqual(0.375, client.get(url + "/labels/original").get_json()["boxes"][0]["left"])
            self.assertEqual(raw, label_path.read_text(encoding="utf-8"))

if __name__ == "__main__":
    unittest.main()
