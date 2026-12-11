import logging
import threading
import time

import cv2
import numpy as np


VEHICLE_LABELS = {"car", "motorcycle", "bus", "truck", "xe_hoi", "xe_tai"}


def in_zone(box, zone):
    x, y, right, bottom = box
    return cv2.pointPolygonTest(zone, ((x + right) / 2, (y + bottom) / 2), False) >= 0


class OverviewReader:
    def __init__(self, camera, zones, weights, device):
        self.camera = camera
        self.zones = np.asarray(zones, dtype=np.float32)
        self.weights = weights
        self.device = device
        self.lock = threading.Lock()
        self.latest = None
        self.error = None
        self.thread = threading.Thread(target=self.run, daemon=True)

    def zone_pixels(self, frame):
        height, width = frame.shape[:2]
        return np.rint(self.zones * [width - 1, height - 1]).astype(np.int32)

    def locate(self, frame, boxes):
        zones = self.zone_pixels(frame)
        occupied = [False] * len(zones)
        parked = []
        for box in boxes:
            box = tuple(round(coordinate) for coordinate in box)
            for index, zone in enumerate(zones):
                if in_zone(box, zone):
                    occupied[index] = True
                    parked.append(box)
                    break
        return occupied, parked

    def detect(self, model, frame, classes):
        options = {"classes": classes, "conf": 0.35, "device": self.device, "verbose": False}
        prediction = model.predict(frame, imgsz=768, **options)[0]
        occupied, parked = self.locate(frame, prediction.boxes.xyxy.tolist())
        zones = self.zone_pixels(frame)
        missed = [(index, cv2.boundingRect(zone)) for index, zone in enumerate(zones) if not occupied[index]]
        if not missed:
            return occupied, parked

        crops = [frame[y:y + height, x:x + width] for _, (x, y, width, height) in missed]
        predictions = model.predict(crops, imgsz=384, **options)
        for (index, (x, y, _, _)), result in zip(missed, predictions):
            for left, top, right, bottom in result.boxes.xyxy.tolist():
                box = (x + round(left), y + round(top), x + round(right), y + round(bottom))
                if in_zone(box, zones[index]):
                    occupied[index] = True
                    parked.append(box)
                    break
        return occupied, parked

    def run(self):
        try:
            from ultralytics import YOLO

            model = YOLO(str(self.weights), task="detect")
            classes = [index for index, name in model.names.items() if name in VEHICLE_LABELS]
            if not classes:
                raise ValueError("Trọng số camera toàn cảnh cần có lớp xe.")
        except Exception:
            logging.exception("Could not load overview detection model")
            with self.lock:
                self.error = "Không tải được mô hình nhận diện ô đỗ."
            return

        stamp = 0
        confirmed = [None] * len(self.zones)
        previous = confirmed.copy()
        while not self.camera.stopped.is_set():
            with self.camera.frames:
                ready = self.camera.frames.wait_for(
                    lambda: self.camera.stopped.is_set()
                    or (self.camera.latest is not None and self.camera.latest[0] > stamp),
                    timeout=1,
                )
                if not ready or self.camera.stopped.is_set():
                    continue
                captured_at, frame = self.camera.latest
            if captured_at - stamp > 2:
                confirmed = [None] * len(self.zones)
                previous = confirmed.copy()
            stamp = captured_at
            try:
                observed, boxes = self.detect(model, frame, classes)
                for index, occupied in enumerate(observed):
                    if occupied == previous[index]:
                        confirmed[index] = occupied
                previous = observed
                with self.lock:
                    self.error = None
                    self.latest = (stamp, tuple(confirmed), boxes)
            except Exception:
                logging.exception("Could not read parking slots")
                with self.lock:
                    self.latest = None
                    self.error = "Lỗi nhận diện ô đỗ."
                confirmed = [None] * len(self.zones)
                previous = confirmed.copy()
                self.camera.stopped.wait(2)
            self.camera.stopped.wait(0.30)

    def view(self):
        if self.latest and time.monotonic() - self.latest[0] <= 2:
            return self.latest
        return None

    def diagnostics(self):
        with self.lock:
            view = self.view()
            return {"occupied": view[1] if view else None, "error": self.error}

    def draw(self, frame, captured_at, scale):
        with self.lock:
            view = self.view()
        occupied = view[1] if view else [None] * len(self.zones)
        for index, (zone, busy) in enumerate(zip(self.zone_pixels(frame), occupied)):
            color = (88, 178, 255) if busy else (150, 239, 168) if busy is False else (190, 190, 190)
            cv2.polylines(frame, [zone], True, color, 2, cv2.LINE_AA)
            x, y = zone[0]
            cv2.putText(frame, str(index + 1), (int(x) + 8, int(y) + 26),
                        cv2.FONT_HERSHEY_SIMPLEX, 0.7, color, 2, cv2.LINE_AA)
        if view and 0 <= captured_at - view[0] <= 1:
            for box in view[2]:
                x, y, right, bottom = (round(value * scale) for value in box)
                cv2.rectangle(frame, (x, y), (right, bottom), (255, 156, 60), 2)
