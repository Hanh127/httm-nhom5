import csv
import os
import re
import subprocess
import threading
import time
from collections import Counter, deque

from .automatic import roi_box


MIN_OCR_CONFIDENCE = 50
PLATE_PATTERN = r"[0-9]{2}[A-Z]{1,2}[0-9]{4,6}"
PREFIX_PATTERN = r"[0-9]{2}[A-Z]{1,2}[0-9]?"
SUFFIX_PATTERN = r"[0-9]{4,5}"
DIRECTSHOW_OPEN_LOCK = threading.Lock()


def plate_text(value):
    return re.sub(r"[\s.\-‐-—−]", "", value.upper())


def normalize_plate(value):
    plate = plate_text(value)
    return plate if re.fullmatch(PLATE_PATTERN, plate) else None


class OCRCamera:
    def __init__(self, source, roi, executable, role="entry", resolution=None, fps=30, zoom=1):
        self.source = source
        self.roi = roi
        self.zoom = zoom
        self.crop = None
        if zoom > 1:
            x, y, width, height = roi
            size = 1 / zoom
            left = min(max(0, x + (width - size) / 2), 1 - size)
            top = min(max(0, y + (height - size) / 2), 1 - size)
            self.crop = (left, top, size, size)
            self.roi = ((max(x, left) - left) / size, (max(y, top) - top) / size,
                        (min(x + width, left + size) - max(x, left)) / size,
                        (min(y + height, top + size) - max(y, top)) / size)
        self.executable = executable
        self.role = role
        self.resolution = resolution
        self.requested_fps = fps
        self.automatic = None
        self.overview = None
        self.frames = threading.Condition()
        self.latest = None
        self.capture_size = None
        self.pixel_format = None
        self.frame_times = deque(maxlen=90)
        self.stopped = threading.Event()
        self.reader = threading.Thread(target=self.capture, daemon=True)
        self.preview_worker = threading.Thread(target=self.encode_stream, daemon=True)
        self.preview_clients = 0
        self.preview_frame = None

    def open_camera(self, cv2):
        if isinstance(self.source, str) and self.source.startswith(("rtsp://", "rtsps://")):
            return cv2.VideoCapture(self.source, cv2.CAP_FFMPEG, [
                cv2.CAP_PROP_OPEN_TIMEOUT_MSEC, 2500,
                cv2.CAP_PROP_READ_TIMEOUT_MSEC, 1500,
            ])
        if os.name == "nt":
            # USB indices on Windows come from DirectShow. Other backends
            # enumerate devices differently and can open a different camera.
            with DIRECTSHOW_OPEN_LOCK:
                return self.open_usb(cv2, cv2.CAP_DSHOW)
        return self.open_usb(cv2, cv2.CAP_ANY)

    def open_usb(self, cv2, backend):
        capture = cv2.VideoCapture(self.source, backend)
        if self.resolution and capture.isOpened():
            width, height = self.resolution
            capture.set(cv2.CAP_PROP_FRAME_WIDTH, width)
            capture.set(cv2.CAP_PROP_FRAME_HEIGHT, height)
            capture.set(cv2.CAP_PROP_FPS, self.requested_fps)
            # DirectShow can renegotiate the format when size or FPS changes.
            capture.set(cv2.CAP_PROP_FOURCC, cv2.VideoWriter_fourcc(*"MJPG"))
        return capture

    def capture(self):
        import cv2

        while not self.stopped.is_set():
            capture = self.open_camera(cv2)
            try:
                code = capture.get(cv2.CAP_PROP_FOURCC) if capture.isOpened() else 0
                fourcc = int(code) if 0 < code <= 0xffffffff else 0
                tag = "".join(chr((fourcc >> shift) & 0xff) for shift in (0, 8, 16, 24))
                while not self.stopped.is_set() and capture.isOpened():
                    ok, frame = capture.read()
                    if not ok:
                        break
                    height, width = frame.shape[:2]
                    frame = self.zoom_frame(frame)
                    with self.frames:
                        now = time.monotonic()
                        self.latest = (now, frame)
                        self.capture_size = (width, height)
                        self.pixel_format = tag if tag.isascii() and tag.isprintable() else None
                        self.frame_times.append(now)
                        self.frames.notify_all()
            finally:
                capture.release()
                with self.frames:
                    self.latest = None
                    self.preview_frame = None
                    self.frame_times.clear()
                    self.frames.notify_all()
            self.stopped.wait(2)

    def zoom_frame(self, frame):
        if self.crop is None:
            return frame
        left, top, right, bottom = roi_box(frame, self.crop)
        return frame[top:max(top + 1, bottom), left:max(left + 1, right)]

    def preview(self):
        with self.frames:
            latest = self.latest
            cached = self.preview_frame
        if latest is None or time.monotonic() - latest[0] > 3:
            return None
        if cached and latest[0] - cached[0] < 0.15:
            return cached[1]
        return self.encode_preview(latest)

    def encode_preview(self, latest):
        import cv2

        source = latest[1]
        scale = min(1, 960 / source.shape[1])
        frame = (cv2.resize(source, None, fx=scale, fy=scale, interpolation=cv2.INTER_AREA)
                 if scale < 1 else source.copy())
        if self.automatic:
            view = self.automatic.view()
            if view and 0 <= latest[0] - view[0] <= 0.35 and view[1].shape == source.shape:
                vehicle, plate = view[2]["vehicle_box"], view[2]["plate_box"]
                for box, color in ((vehicle, (255, 156, 60)), (plate, (150, 239, 168))):
                    if box:
                        scaled = tuple(round(value * scale) for value in box)
                        cv2.rectangle(frame, scaled[:2], scaled[2:], color, 2)
        if self.overview:
            self.overview.draw(frame, latest[0], scale)
        if self.role != "overview" and not self.automatic:
            left, top, right, bottom = roi_box(frame, self.roi)
            cv2.rectangle(frame, (left, top), (right - 1, bottom - 1), (150, 239, 168), 1)
        ok, jpeg = cv2.imencode(".jpg", frame, [cv2.IMWRITE_JPEG_QUALITY, 72])
        return jpeg.tobytes() if ok else None

    def encode_stream(self):
        encoded_at = 0
        while not self.stopped.is_set():
            with self.frames:
                self.frames.wait_for(lambda: self.stopped.is_set() or (
                    self.preview_clients and self.latest and self.latest[0] > encoded_at), timeout=1)
                if self.stopped.is_set():
                    return
                latest = self.latest
                if not self.preview_clients or not latest or latest[0] <= encoded_at:
                    continue
            encoded_at = latest[0]
            jpeg = self.encode_preview(latest)
            if jpeg is not None:
                with self.frames:
                    if self.latest is not None and self.latest[0] - encoded_at <= 0.35:
                        self.preview_frame = (encoded_at, jpeg)
                    self.frames.notify_all()

    def multipart_preview(self):
        sent_at = 0
        with self.frames:
            self.preview_clients += 1
            if self.preview_worker.ident is None:
                self.preview_worker.start()
            self.frames.notify_all()
        try:
            while not self.stopped.is_set():
                with self.frames:
                    ready = self.frames.wait_for(lambda: self.stopped.is_set() or (
                        self.preview_frame and self.preview_frame[0] > sent_at), timeout=5)
                    if not ready or self.stopped.is_set():
                        return
                    sent_at, jpeg = self.preview_frame
                yield (b"--frame\r\nContent-Type: image/jpeg\r\nContent-Length: "
                       + str(len(jpeg)).encode("ascii") + b"\r\n\r\n" + jpeg + b"\r\n")
        finally:
            with self.frames:
                self.preview_clients -= 1

    def diagnostics(self):
        with self.frames:
            if self.latest is None:
                return {"online": False}
            age = time.monotonic() - self.latest[0]
            if age > 3:
                return {"online": False}
            height, width = self.latest[1].shape[:2]
            capture_width, capture_height = self.capture_size or (width, height)
            span = self.frame_times[-1] - self.frame_times[0]
            fps = (len(self.frame_times) - 1) / span if span else None
            return {"online": True, "width": capture_width, "height": capture_height,
                    "frame_width": width, "frame_height": height, "zoom": self.zoom,
                    "pixel_format": self.pixel_format,
                    "fps": round(fps, 1) if fps is not None else None,
                    "age_ms": round(age * 1000)}

    def read_plate(self):
        if self.automatic:
            return self.automatic.read_plate()
        import cv2

        seen = time.monotonic()
        deadline = seen + 8
        votes = Counter()
        frames_read = 0
        for _ in range(5):
            with self.frames:
                found = self.frames.wait_for(
                    lambda: self.stopped.is_set() or (self.latest is not None and self.latest[0] > seen),
                    timeout=max(0, min(2, deadline - time.monotonic())),
                )
                if not found or self.stopped.is_set() or time.monotonic() >= deadline:
                    break
                seen, frame = self.latest
            frames_read += 1
            plate = self.read_frame(cv2, frame, deadline)
            if plate:
                votes[plate] += 1
                if votes[plate] >= 2:
                    return plate
        if not frames_read and not self.stopped.is_set():
            raise RuntimeError("Camera chưa gửi khung hình mới")
        return None

    def read_frame(self, cv2, frame, deadline):
        left, top, right, bottom = roi_box(frame, self.roi)
        cropped = frame[top:bottom, left:right]
        if cropped.size == 0:
            return None
        return self.read_crop(cv2, cropped, deadline)

    def plate_image(self, cv2, crop):
        gray = cv2.cvtColor(crop, cv2.COLOR_BGR2GRAY)
        height, width = gray.shape
        _, mask = cv2.threshold(gray, 0, 255, cv2.THRESH_BINARY | cv2.THRESH_OTSU)
        contours, _ = cv2.findContours(mask, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
        if contours:
            contour = max(contours, key=cv2.contourArea)
            x, y, w, h = cv2.boundingRect(contour)
            if (cv2.contourArea(contour) >= 0.45 * gray.size
                    and w >= 0.65 * width and h >= 0.65 * height):
                dx, dy = round(w * 0.07), round(h * 0.07)
                gray = gray[y + dy:y + h - dy, x + dx:x + w - dx]
        scale = max(1, min(4, 160 / gray.shape[0]))
        return cv2.resize(gray, None, fx=scale, fy=scale, interpolation=cv2.INTER_CUBIC)

    def read_crop(self, cv2, cropped, deadline):
        if min(cropped.shape[:2]) < 8:
            return None
        gray = self.plate_image(cv2, cropped)
        height, width = gray.shape
        block_size = max(11, (height // 3) | 1)
        image = cv2.adaptiveThreshold(gray, 255, cv2.ADAPTIVE_THRESH_GAUSSIAN_C,
                                      cv2.THRESH_BINARY, block_size, 13)
        rows = self.text_rows(cv2, image)
        if len(rows) == 2:
            prefix = self.read_line(cv2, rows[0], PREFIX_PATTERN, deadline)
            suffix = self.read_line(cv2, rows[1], SUFFIX_PATTERN, deadline) if prefix else None
            if suffix:
                return normalize_plate(prefix + suffix)
        if len(rows) == 1:
            plate = self.read_line(cv2, rows[0], PLATE_PATTERN, deadline)
            if plate:
                return plate
        layout = "7" if width >= 2.4 * height else "6"
        for variant in (image, gray):
            padded = cv2.copyMakeBorder(variant, 12, 12, 12, 12, cv2.BORDER_CONSTANT, value=255)
            plate = self.words_to_plate(self.read_words(cv2, padded, layout, deadline))
            if plate:
                return plate
        return None

    def text_rows(self, cv2, image):
        import numpy as np

        height, width = image.shape
        count, labels, stats, _ = cv2.connectedComponentsWithStats(cv2.bitwise_not(image))
        keep = np.zeros(count, dtype=np.uint8)
        for label in range(1, count):
            _, _, w, h, pixels = stats[label]
            if (height * 0.08 <= h <= height * 0.76 and 2 <= w <= width * 0.40
                    and pixels >= max(6, height * width * 0.0003)):
                keep[label] = 255
        glyphs = keep[labels]
        active = np.count_nonzero(glyphs, axis=1) >= max(3, round(width * 0.018))
        edges = np.flatnonzero(np.diff(np.r_[False, active, False]))
        return [cv2.bitwise_not(glyphs[start:end]) for start, end in zip(edges[::2], edges[1::2])
                if end - start >= max(8, round(height * 0.08))]

    def words_to_plate(self, words):
        if not words or min(float(word["conf"]) for word in words) < MIN_OCR_CONFIDENCE:
            return None
        lines = {}
        for word in words:
            row_id = tuple(word[key] for key in ("block_num", "par_num", "line_num"))
            lines[row_id] = lines.get(row_id, "") + word["text"]
        chunks = [plate_text(line) for line in lines.values()]
        if len(chunks) == 1:
            return normalize_plate(chunks[0])
        if len(chunks) == 2:
            prefix, suffix = chunks
            if re.fullmatch(PREFIX_PATTERN, prefix) and re.fullmatch(SUFFIX_PATTERN, suffix):
                return normalize_plate(prefix + suffix)
        return None

    def read_line(self, cv2, row, pattern, deadline):
        points = cv2.findNonZero(cv2.bitwise_not(row))
        if points is None:
            return None
        x, y, w, h = cv2.boundingRect(points)
        scale = max(1, 28 / h)
        text_area = cv2.resize(row[y:y + h, x:x + w], None, fx=scale, fy=scale,
                               interpolation=cv2.INTER_CUBIC)
        image = cv2.copyMakeBorder(text_area, 10, 10, 10, 10, cv2.BORDER_CONSTANT, value=255)
        for layout in ("7", "13"):
            words = self.read_words(cv2, image, layout, deadline)
            text = plate_text("".join(word["text"] for word in words))
            if (words and min(float(word["conf"]) for word in words) >= MIN_OCR_CONFIDENCE
                    and re.fullmatch(pattern, text)):
                return text
        return None

    def read_words(self, cv2, image, layout, deadline):
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            return []
        ok, encoded = cv2.imencode(".png", image)
        if not ok:
            return []
        try:
            result = subprocess.run(
                [self.executable, "stdin", "stdout", "--psm", layout, "-c",
                 "load_system_dawg=0", "-c", "load_freq_dawg=0", "tsv"],
                input=encoded.tobytes(), capture_output=True, check=True,
                timeout=min(2, remaining), env=dict(os.environ, OMP_THREAD_LIMIT="1"),
            )
        except subprocess.TimeoutExpired:
            return []
        except (OSError, subprocess.CalledProcessError) as error:
            raise RuntimeError("Không chạy được Tesseract OCR") from error
        rows = csv.DictReader(result.stdout.decode("utf-8", errors="replace").splitlines(), delimiter="\t")
        return [row for row in rows if row["text"]]
