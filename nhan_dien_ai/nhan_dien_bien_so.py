"""AI pipeline for Car/Truck detection and Vietnamese License Plate Recognition (ALPR)."""

from __future__ import annotations

import os
import re
from dataclasses import dataclass
from typing import Optional

import cv2
import easyocr
import numpy as np
from ultralytics import YOLO

# COCO class IDs: strictly Car (2) and Truck (7)
VEHICLE_CLASSES = {
    2: "oto",
    7: "xe_tai",
}

VEHICLE_LABELS_VI = {
    "oto": "Ô tô",
    "xe_tai": "Xe tải",
}

# Common OCR character confusions by expected position in Vietnamese plates
DIGIT_CORRECTIONS = {"O": "0", "Q": "0", "D": "0", "I": "1", "L": "1", "Z": "2", "S": "5", "B": "8", "G": "6"}
LETTER_CORRECTIONS = {"0": "O", "1": "I", "2": "Z", "5": "S", "8": "B", "6": "G"}


@dataclass
class DetectionResult:
    vehicle_type: Optional[str]          # "oto" | "xe_tai" | None
    vehicle_label: str                   # "Ô tô" | "Xe tải" | "Không xác định"
    vehicle_conf: float
    vehicle_bbox: Optional[tuple[int, int, int, int]]
    plate_number: Optional[str]          # Normalized e.g. "61A-12345"
    plate_raw: str
    plate_conf: float
    plate_bbox: Optional[tuple[int, int, int, int]]


class SmartParkingALPR:
    """Detects cars/trucks and reads 1-line or 2-line Vietnamese license plates."""

    def __init__(
        self,
        vehicle_model_path: str = "yolov8n.pt",
        plate_model_path: Optional[str] = "models/plate_yolov8.onnx",
        use_gpu: bool = False,
    ) -> None:
        self.vehicle_model = YOLO(vehicle_model_path)
        self.plate_model = (
            YOLO(plate_model_path)
            if plate_model_path and os.path.exists(plate_model_path)
            else None
        )
        self.reader = easyocr.Reader(["en"], gpu=use_gpu, verbose=False)

    def detect_vehicle(self, frame: np.ndarray, conf_thres: float = 0.4) -> tuple[Optional[str], float, Optional[tuple[int, int, int, int]]]:
        """Detect the largest car or truck in the frame."""
        results = self.vehicle_model.predict(
            frame,
            classes=list(VEHICLE_CLASSES.keys()),
            conf=conf_thres,
            verbose=False,
        )
        best_type, best_conf, best_bbox, best_area = None, 0.0, None, 0

        for res in results:
            for box in res.boxes:
                cls_id = int(box.cls[0])
                if cls_id not in VEHICLE_CLASSES:
                    continue
                x1, y1, x2, y2 = map(int, box.xyxy[0].tolist())
                area = max(0, x2 - x1) * max(0, y2 - y1)
                if area > best_area:
                    best_area = area
                    best_type = VEHICLE_CLASSES[cls_id]
                    best_conf = float(box.conf[0])
                    best_bbox = (x1, y1, x2, y2)

        return best_type, best_conf, best_bbox

    def _locate_plate_yolo(self, roi: np.ndarray, conf_thres: float = 0.35) -> Optional[tuple[int, int, int, int]]:
        """Locate license plate using a dedicated YOLO plate model."""
        if self.plate_model is None:
            return None
        results = self.plate_model.predict(roi, conf=conf_thres, verbose=False)
        best_bbox, best_conf = None, 0.0
        for res in results:
            for box in res.boxes:
                conf = float(box.conf[0])
                if conf > best_conf:
                    best_conf = conf
                    x1, y1, x2, y2 = map(int, box.xyxy[0].tolist())
                    best_bbox = (x1, y1, x2, y2)
        return best_bbox

    @staticmethod
    def _locate_plate_opencv(roi: np.ndarray) -> Optional[tuple[int, int, int, int]]:
        """Fallback plate localization using edge + contour geometry (1-line & 2-line VN plates)."""
        gray = cv2.cvtColor(roi, cv2.COLOR_BGR2GRAY)
        blur = cv2.bilateralFilter(gray, 11, 17, 17)
        edged = cv2.Canny(blur, 30, 200)

        contours, _ = cv2.findContours(edged, cv2.RETR_TREE, cv2.CHAIN_APPROX_SIMPLE)
        contours = sorted(contours, key=cv2.contourArea, reverse=True)[:25]

        h_roi, w_roi = roi.shape[:2]
        for cnt in contours:
            peri = cv2.arcLength(cnt, True)
            approx = cv2.approxPolyDP(cnt, 0.02 * peri, True)
            x, y, w, h = cv2.boundingRect(approx)
            if h == 0 or w < w_roi * 0.08 or h < h_roi * 0.04:
                continue
            aspect = w / float(h)
            # 2-line square VN plate (~1.2-1.7) or 1-line long VN plate (~3.0-5.2)
            if (1.1 <= aspect <= 1.85) or (2.8 <= aspect <= 5.5):
                return (x, y, x + w, y + h)
        return None

    @staticmethod
    def _preprocess_plate(plate_img: np.ndarray) -> np.ndarray:
        """Upscale and enhance contrast of cropped plate for better OCR."""
        h, w = plate_img.shape[:2]
        if w < 220:
            scale = 220.0 / max(1, w)
            plate_img = cv2.resize(plate_img, None, fx=scale, fy=scale, interpolation=cv2.INTER_CUBIC)
        gray = cv2.cvtColor(plate_img, cv2.COLOR_BGR2GRAY)
        clahe = cv2.createCLAHE(clipLimit=2.0, tileGridSize=(8, 8))
        enhanced = clahe.apply(gray)
        return enhanced

    @staticmethod
    def normalize_vn_plate(raw_text: str) -> Optional[str]:
        """Clean and normalize OCR text into standard Vietnamese car/truck plate format."""
        cleaned = re.sub(r"[^A-Z0-9]", "", raw_text.upper())
        if len(cleaned) < 7 or len(cleaned) > 9:
            return None

        chars = list(cleaned)
        # First 2 chars are province code (digits)
        for i in (0, 1):
            chars[i] = DIGIT_CORRECTIONS.get(chars[i], chars[i])
        # 3rd char is series letter (A, B, C, D, E, F, G, H, K, L, M, N, P, S, T, U, V, X, Y, Z)
        chars[2] = LETTER_CORRECTIONS.get(chars[2], chars[2])
        # Remaining tail (4 or 5 digits, sometimes 4th char is digit/letter for special plates)
        for i in range(3, len(chars)):
            chars[i] = DIGIT_CORRECTIONS.get(chars[i], chars[i])

        fixed = "".join(chars)
        match = re.match(r"^(\d{2}[A-Z][A-Z0-9]?)(\d{4,5})$", fixed)
        if not match:
            return None
        return f"{match.group(1)}-{match.group(2)}"

    def read_plate(self, plate_img: np.ndarray) -> tuple[Optional[str], str, float]:
        """Run OCR on cropped plate image, supporting 1-line and 2-line plates."""
        if plate_img.size == 0:
            return None, "", 0.0

        processed = self._preprocess_plate(plate_img)
        ocr_results = self.reader.readtext(processed, detail=1, paragraph=False)
        if not ocr_results:
            return None, "", 0.0

        # Sort top-to-bottom, then left-to-right so 2-line plates join in proper order
        ocr_results.sort(key=lambda item: (round(item[0][0][1] / 20), item[0][0][0]))
        raw_parts = [res[1] for res in ocr_results]
        confs = [float(res[2]) for res in ocr_results]

        raw_joined = " ".join(raw_parts)
        avg_conf = sum(confs) / len(confs)
        normalized = self.normalize_vn_plate(raw_joined)
        return normalized, raw_joined, avg_conf

    def process_frame(self, frame: np.ndarray) -> DetectionResult:
        """Full ALPR pipeline on one camera frame."""
        v_type, v_conf, v_bbox = self.detect_vehicle(frame)
        v_label = VEHICLE_LABELS_VI.get(v_type, "Không xác định") if v_type else "Không xác định"

        # Crop to vehicle ROI if detected; otherwise search full frame
        if v_bbox is not None:
            vx1, vy1, vx2, vy2 = v_bbox
            roi = frame[vy1:vy2, vx1:vx2]
            offset_x, offset_y = vx1, vy1
        else:
            roi = frame
            offset_x, offset_y = 0, 0

        plate_box_rel = self._locate_plate_yolo(roi) or self._locate_plate_opencv(roi)
        if plate_box_rel is None:
            return DetectionResult(
                vehicle_type=v_type,
                vehicle_label=v_label,
                vehicle_conf=v_conf,
                vehicle_bbox=v_bbox,
                plate_number=None,
                plate_raw="",
                plate_conf=0.0,
                plate_bbox=None,
            )

        px1, py1, px2, py2 = plate_box_rel
        plate_crop = roi[py1:py2, px1:px2]
        plate_num, plate_raw, plate_conf = self.read_plate(plate_crop)
        plate_bbox_abs = (px1 + offset_x, py1 + offset_y, px2 + offset_x, py2 + offset_y)

        return DetectionResult(
            vehicle_type=v_type,
            vehicle_label=v_label,
            vehicle_conf=v_conf,
            vehicle_bbox=v_bbox,
            plate_number=plate_num,
            plate_raw=plate_raw,
            plate_conf=plate_conf,
            plate_bbox=plate_bbox_abs,
        )


def draw_annotations(frame: np.ndarray, res: DetectionResult) -> np.ndarray:
    """Draw bounding boxes and labels onto a copy of the frame."""
    vis = frame.copy()
    if res.vehicle_bbox:
        x1, y1, x2, y2 = res.vehicle_bbox
        cv2.rectangle(vis, (x1, y1), (x2, y2), (0, 200, 0), 2)
        cv2.putText(
            vis,
            f"{res.vehicle_label} ({res.vehicle_conf:.2f})",
            (x1, max(20, y1 - 8)),
            cv2.FONT_HERSHEY_SIMPLEX,
            0.7,
            (0, 200, 0),
            2,
        )
    if res.plate_bbox:
        x1, y1, x2, y2 = res.plate_bbox
        cv2.rectangle(vis, (x1, y1), (x2, y2), (0, 165, 255), 2)
        label = res.plate_number or f"RAW: {res.plate_raw}"
        cv2.putText(
            vis,
            label,
            (x1, max(20, y1 - 8)),
            cv2.FONT_HERSHEY_SIMPLEX,
            0.7,
            (0, 165, 255),
            2,
        )
    return vis
