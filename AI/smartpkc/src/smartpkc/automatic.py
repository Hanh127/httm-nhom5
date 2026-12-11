import logging
import os
import threading
import time
from collections import Counter, deque
from typing import NamedTuple

from .cuda import onnx_session, require_cuda


VEHICLE_CLASSES = [2, 3, 5, 7]
MAX_RESULT_AGE = 4
CLEAR_DELAY = 1.3
COLLECTION_TIME = 0.65
SCAN_TIMEOUT = 7
BATCH_SIZE = 5
MIN_PLATE_ONLY_CONFIDENCE = 0.40


def area(box):
    x, y, right, bottom = box
    return max(0, right - x) * max(0, bottom - y)


def intersection(a, b):
    return area((max(a[0], b[0]), max(a[1], b[1]), min(a[2], b[2]), min(a[3], b[3])))


def roi_box(frame, roi):
    height, width = frame.shape[:2]
    x, y, w, h = roi
    return (round(x * width), round(y * height), round((x + w) * width), round((y + h) * height))


def expand(box, width, height, amount):
    x, y, right, bottom = box
    dx, dy = round((right - x) * amount), round((bottom - y) * amount)
    return max(0, x - dx), max(0, y - dy), min(width, right + dx), min(height, bottom + dy)


def select_vehicle(candidates, region):
    region_area = area(region)
    options = []
    for box, score in candidates:
        overlap = intersection(box, region)
        if overlap > 0 and overlap >= 0.20 * min(area(box), region_area):
            options.append((box, score, overlap / region_area * score))
    if options:
        box, score, _ = max(options, key=lambda item: item[2])
        return box, score
    return None, None


class Detectors:
    def __init__(self, model_dir, device="cpu"):
        import cv2
        import numpy as np
        import torch
        from ultralytics import YOLO

        self.cv2 = cv2
        self.np = np
        self.device = device
        torch.set_num_threads(min(4, os.cpu_count() or 1))
        self.vehicle_model = YOLO(str(model_dir / "yolo11n.pt"))
        self.plate_model = onnx_session(model_dir / "plate-yolov9t.onnx", device)
        model_input = self.plate_model.get_inputs()[0]
        self.plate_input = model_input.name
        self.plate_size = model_input.shape[-1]

    def locate_vehicle(self, frame, roi):
        prediction = self.vehicle_model.predict(
            frame, imgsz=640, classes=VEHICLE_CLASSES, conf=0.20, verbose=False, device=self.device,
        )[0]
        boxes = ((tuple(round(value) for value in coords), score)
                 for coords, score in zip(prediction.boxes.xyxy.tolist(), prediction.boxes.conf.tolist()))
        return select_vehicle(boxes, roi_box(frame, roi))

    def detect(self, frame, roi):
        vehicle = self.locate_vehicle(frame, roi)
        return vehicle, self.locate_plate(frame, vehicle[0], roi_box(frame, roi))

    def plate_candidates(self, frame):
        height, width = frame.shape[:2]
        if min(height, width) < 2:
            return
        size = self.plate_size
        scale = min(size / width, size / height)
        scaled_w = max(1, round(width * scale))
        scaled_h = max(1, round(height * scale))
        left, top = (size - scaled_w) // 2, (size - scaled_h) // 2
        canvas = self.np.full((size, size, 3), 114, dtype=self.np.uint8)
        canvas[top:top + scaled_h, left:left + scaled_w] = self.cv2.resize(frame, (scaled_w, scaled_h))
        blob = self.cv2.dnn.blobFromImage(canvas, 1 / 255, swapRB=True)
        rows = self.plate_model.run(None, {self.plate_input: blob})[0]
        for _, x, y, right, bottom, _, score in rows:
            if score < 0.22:
                continue
            box = (max(0, round((x - left) / scale)), max(0, round((y - top) / scale)),
                   min(width, round((right - left) / scale)), min(height, round((bottom - top) / scale)))
            if area(box) > 0:
                yield box, float(score)

    def locate_plate(self, frame, vehicle, region):
        height, width = frame.shape[:2]
        allowed = expand(vehicle, width, height, 0.12) if vehicle else None

        def candidates(search):
            x, y, right, bottom = search
            return [((a + x, b + y, c + x, d + y), score)
                    for (a, b, c, d), score in self.plate_candidates(frame[y:bottom, x:right])]

        plates = candidates(region)
        if allowed:
            associated = [(box, score) for box, score in plates
                          if intersection(box, allowed) >= 0.8 * area(box)]
            if associated:
                return max(associated, key=lambda item: item[1])
            focused = (max(region[0], allowed[0]), max(region[1], allowed[1]),
                       min(region[2], allowed[2]), min(region[3], allowed[3]))
            if 0 < area(focused) < 0.8 * area(region):
                x, y, right, bottom = focused
                lower = (x, y + (bottom - y) // 3, right, bottom)
                associated = candidates(focused) or candidates(lower)
                if associated:
                    return max(associated, key=lambda item: item[1])
        if not plates:
            return None, None
        best_box, best_score = max(plates, key=lambda item: item[1])
        if best_score < MIN_PLATE_ONLY_CONFIDENCE:
            zoom = expand(best_box, width, height, 1.25)
            focused = (max(region[0], zoom[0]), max(region[1], zoom[1]),
                       min(region[2], zoom[2]), min(region[3], zoom[3]))
            if area(focused) < 0.8 * area(region):
                aligned = [(box, score) for box, score in candidates(focused)
                           if intersection(box, best_box) >= 0.5 * max(area(box), area(best_box))]
                if aligned:
                    return max([(best_box, best_score), *aligned], key=lambda item: item[1])
        return best_box, best_score


class EntryDetectors:
    def __init__(self, weights, legacy=None, device="cpu"):
        import cv2
        import torch
        from ultralytics import YOLO

        self.cv2 = cv2
        self.device = device
        if device == "cuda:0":
            require_cuda()
        torch.set_num_threads(min(4, os.cpu_count() or 1))
        self.model = YOLO(str(weights), task="detect")
        self.vehicle_classes = {index for index, name in self.model.names.items() if name in ("xe_hoi", "xe_tai")}
        self.plate_classes = {index for index, name in self.model.names.items() if name == "bien_so"}
        if not self.vehicle_classes or not self.plate_classes:
            raise ValueError("Model cổng vào cần lớp xe và lớp bien_so.")
        self.legacy = legacy

    def detect(self, frame, roi):
        region = roi_box(frame, roi)
        height, width = frame.shape[:2]
        raw = self.model.predict(
            frame, imgsz=768, conf=0.20, verbose=False, device=self.device,
        )[0].boxes
        vehicles, plates = [], []
        for coords, cls, confidence in zip(raw.xyxy.tolist(), raw.cls.tolist(), raw.conf.tolist()):
            box = tuple(round(value) for value in coords)
            box_area = area(box)
            if not box_area:
                continue
            if cls in self.vehicle_classes:
                vehicles.append((box, confidence))
            elif cls in self.plate_classes and intersection(box, region) >= 0.65 * box_area:
                plates.append((box, confidence))

        vehicle = select_vehicle(vehicles, region)
        if not vehicle[0] and self.legacy:
            vehicle = self.legacy.locate_vehicle(frame, roi)
        if vehicle[0]:
            allowed = expand(vehicle[0], width, height, 0.12)
            associated = [plate for plate in plates if intersection(plate[0], allowed) >= 0.8 * area(plate[0])]
            plates = associated or plates
        if plates:
            return vehicle, max(plates, key=lambda candidate: candidate[1])
        if self.legacy:
            return vehicle, self.legacy.locate_plate(frame, vehicle[0], region)
        return vehicle, (None, None)


class PlateFrame(NamedTuple):
    sharpness: float
    captured_at: float
    crop: object
    strong: bool
    tight_crop: object = None
    wide_crop: object = None
    text_crops: tuple = ()


class AutomaticReader:
    def __init__(self, camera, model_dir, entry_model=None, text_reader=None, device="cpu"):
        self.camera = camera
        self.model_dir = model_dir
        self.entry_model = entry_model
        self.text_reader = text_reader
        self.device = device
        self.require_vehicle = getattr(camera, "role", None) == "entry"
        self.read_lock = threading.Lock()
        self.updated = threading.Condition()
        self.thread = threading.Thread(target=self.run, daemon=True)
        self.latest = None
        self.analysis_times = deque(maxlen=90)
        self.error = None
        self.requested_at = 0
        self.handled_request = 0
        self.reset_scan()

    def reset_scan(self, request_at=None):
        self.scan_request = request_at
        self.started_at = None
        self.presence_count = 0
        self.presence_box = None
        self.clear_since = None
        self.plate_box = None
        self.samples = []
        self.votes = []
        self.crop_agreements = set()
        self.crop_conflict = False
        self.finished = None

    def run(self):
        try:
            detectors = Detectors(self.model_dir, self.device)
            if self.entry_model:
                detectors = EntryDetectors(self.entry_model, legacy=detectors, device=self.device)
            if self.text_reader:
                self.text_reader.load()
        except Exception:
            logging.exception("Could not load the automatic recognition models")
            self.set_error("Không tải được mô hình nhận diện")
            return
        last_frame_at = 0
        while not self.camera.stopped.is_set():
            with self.camera.frames:
                ready = self.camera.frames.wait_for(
                    lambda: self.camera.stopped.is_set()
                    or (self.camera.latest is not None and self.camera.latest[0] > last_frame_at),
                    timeout=1,
                )
                if not ready or self.camera.stopped.is_set():
                    continue
                last_frame_at, frame = self.camera.latest
            started = time.monotonic()
            try:
                result = self.analyze(detectors, frame, last_frame_at,
                                      lambda state: self.publish(last_frame_at, frame, state))
            except Exception:
                logging.exception("Automatic gate recognition failed")
                self.set_error("Lỗi xử lý hình ảnh")
                self.camera.stopped.wait(2)
                continue
            with self.updated:
                self.analysis_times.append(time.monotonic())
            self.publish(last_frame_at, frame, result)
            remaining = (0.12 if self.device == "cpu" else 0) - (time.monotonic() - started)
            if remaining > 0:
                self.camera.stopped.wait(remaining)

    def publish(self, frame_at, frame, result):
        with self.updated:
            self.error = None
            self.latest = (frame_at, frame, result.copy())
            self.updated.notify_all()

    def set_error(self, error):
        self.reset_scan()
        with self.updated:
            self.error = error
            self.latest = None
            self.analysis_times.clear()
            self.updated.notify_all()

    def analyze(self, detectors, frame, frame_at, report=None):
        detection_started = time.monotonic()
        (vehicle, vehicle_score), (plate, plate_score) = detectors.detect(frame, self.camera.roi)
        result = {"vehicle_box": vehicle, "plate_box": plate, "plate": None, "stage": "idle",
                  "detection_ms": round((time.monotonic() - detection_started) * 1000)}
        if vehicle is not None:
            result["vehicle_confidence"] = round(vehicle_score, 2)
        if plate is not None:
            result["plate_confidence"] = round(plate_score, 2)

        present = vehicle is not None or plate is not None
        with self.updated:
            requested = self.requested_at
        if requested > self.handled_request and frame_at >= requested:
            self.handled_request = requested
            self.reset_scan(requested)
            self.started_at = frame_at

        if present:
            self.clear_since = None
            if (self.started_at is None and vehicle is None and plate and self.presence_box
                    and intersection(plate, self.presence_box) < 0.30 * max(area(plate), area(self.presence_box))):
                self.presence_count = 0
            self.presence_box = plate
            self.presence_count += 1
            if self.started_at is None and self.presence_count >= 2:
                self.started_at = frame_at
        else:
            if self.started_at is None:
                self.presence_count = 0
            if self.clear_since is None:
                self.clear_since = frame_at
            if (self.finished or self.presence_count) and frame_at - self.clear_since >= CLEAR_DELAY:
                self.reset_scan()

        result["request_at"] = self.scan_request
        if self.finished:
            return {**result, **self.finished}
        if self.started_at is None:
            return result
        if frame_at - self.started_at >= SCAN_TIMEOUT:
            self.finished = {"stage": "unclear" if self.plate_box else "no_plate", "plate": self.tentative_plate()}
            return {**result, **self.finished}
        if plate is not None:
            self.collect(detectors.cv2, frame, frame_at, vehicle, plate, plate_score)
        result["stage"] = "collecting" if self.samples else "locating"

        if self.samples and (len(self.samples) >= BATCH_SIZE or frame_at - self.samples[0].captured_at >= COLLECTION_TIME):
            batch, self.samples = self.samples, []
            result["stage"] = "reading"
            if report:
                report(result)
            self.finished = self.read_batch(detectors.cv2, batch)
        return {**result, **(self.finished or {})}

    def collect(self, cv2, frame, frame_at, vehicle, plate, score):
        if self.plate_box and intersection(plate, self.plate_box) < 0.30 * max(area(plate), area(self.plate_box)):
            self.samples.clear()
            self.votes.clear()
            self.crop_agreements.clear()
            self.crop_conflict = False
        self.plate_box = plate
        height, width = frame.shape[:2]
        supported = (vehicle is not None
                     and intersection(plate, expand(vehicle, width, height, 0.12)) >= 0.8 * area(plate))
        left, top, right, bottom = expand(plate, width, height, 0.07)
        crop = frame[top:bottom, left:right]
        if min(crop.shape[:2]) < 8:
            return
        gray = cv2.cvtColor(crop, cv2.COLOR_BGR2GRAY)
        scaled = cv2.resize(gray, (128, 64), interpolation=cv2.INTER_AREA)
        sharpness = cv2.Laplacian(scaled, cv2.CV_64F).var()
        tight = wide = None
        if self.entry_model and not self.text_reader:
            x, y, right, bottom = plate
            tight = frame[y:bottom, x:right].copy()
            x, y, right, bottom = expand(plate, width, height, 0.13)
            wide = frame[y:bottom, x:right].copy()
        text_crops = []
        if self.text_reader:
            for margin in (0.14, 0.30):
                x, y, right, bottom = expand(plate, width, height, margin)
                text_crops.append(frame[y:bottom, x:right].copy())
        self.samples.append(PlateFrame(sharpness, frame_at, crop.copy(),
                                       supported or (not self.require_vehicle and score >= MIN_PLATE_ONLY_CONFIDENCE),
                                       tight, wide, tuple(text_crops)))

    def read_batch(self, cv2, frames):
        deadline = time.monotonic() + (2.7 if self.entry_model else 2.2)
        for sample in sorted(frames, key=lambda item: item.sharpness, reverse=True):
            now = time.monotonic()
            if now >= deadline or self.camera.stopped.is_set():
                break
            if self.entry_model:
                if self.text_reader:
                    variants = [self.text_reader.read(cv2, image) for image in sample.text_crops]
                else:
                    variants = [self.camera.read_crop(cv2, img, min(deadline, time.monotonic() + 0.55))
                                for img in (sample.crop, sample.tight_crop, sample.wide_crop)]
                candidates = {value for value in variants if value}
                if len(candidates) > 1:
                    self.crop_conflict = True
                    continue
                candidate = next(iter(candidates), None)
                if sample.strong and all(variants):
                    self.crop_agreements.add(candidate)
            else:
                candidate = self.camera.read_crop(cv2, sample.crop, min(deadline, now + 0.95))
            if not candidate:
                continue
            self.votes.append((sample.captured_at, candidate, sample.strong))
            if not self.entry_model:
                matches = [stamp for stamp, value, strong in self.votes if value == candidate and strong]
                if len(matches) >= 2:
                    return self.confirmed(candidate, matches)

        if self.entry_model and not self.crop_conflict:
            strong = [(stamp, value) for stamp, value, reliable in self.votes if reliable]
            candidates = {value for _, value in strong}
            if len(strong) >= 2 and len(candidates) == 1:
                candidate = next(iter(candidates))
                if candidate in self.crop_agreements:
                    return self.confirmed(candidate, [stamp for stamp, _ in strong])
        return None

    def confirmed(self, candidate, stamps):
        return {"stage": "verified", "plate": candidate, "verified": True, "confirmed_at": max(stamps)}

    def tentative_plate(self):
        readings = Counter(value for _, value, _ in self.votes).most_common(2)
        if readings and readings[0][1] >= 2 and (len(readings) == 1 or readings[0][1] > readings[1][1]):
            return readings[0][0]
        return None

    def view(self):
        with self.updated:
            if self.latest is not None and time.monotonic() - self.latest[0] < MAX_RESULT_AGE:
                return self.latest
            return None

    def diagnostics(self):
        with self.updated:
            current = self.view()
            engines = {"model": self.entry_model.stem if self.entry_model else "generic",
                       "ocr": "paddleocr" if self.text_reader else "tesseract", "device": self.device}
            if not current:
                return {**engines, "error": self.error, "pending": True}
            if len(self.analysis_times) > 1:
                duration = self.analysis_times[-1] - self.analysis_times[0]
                if duration > 0:
                    engines["detection_fps"] = round((len(self.analysis_times) - 1) / duration, 1)
            return {**engines, **{key: value for key, value in current[2].items()
                                  if key not in ("confirmed_at", "request_at")}}

    def read_plate(self):
        with self.read_lock, self.updated:
            started = time.monotonic()
            self.requested_at = started

            def finished():
                return (self.latest is not None and self.latest[0] >= started
                        and self.latest[2].get("request_at") == started
                        and self.latest[2].get("stage") in ("verified", "unclear", "no_plate"))

            self.updated.wait_for(lambda: self.camera.stopped.is_set() or self.error is not None or finished(),
                                  timeout=8)
            if self.error:
                raise RuntimeError(self.error)
            if finished():
                result = self.latest[2]
                if result.get("confirmed_at", -1) >= started:
                    return result["plate"]
                if result["stage"] == "no_plate":
                    raise RuntimeError("Chưa khoanh được biển tại vạch dừng.")
        return None
