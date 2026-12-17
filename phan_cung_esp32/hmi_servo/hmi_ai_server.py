"""Web server tích hợp HMI (ESP32-S3 UART) + Nhận diện AI 2 Camera (yolo11n-entry.pt + EasyOCR)."""

from __future__ import annotations

import base64
import json
import subprocess
import sys
import threading
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Optional

import cv2
import numpy as np
from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse, StreamingResponse
from pydantic import BaseModel
from ultralytics import YOLO

SERVER_DIR = Path(__file__).resolve().parent
REPO_ROOT = SERVER_DIR.parent.parent
AI_DIR = REPO_ROOT / "AI"
MODEL_DIR = AI_DIR / "smartpkc" / "data" / "models"
for source_dir in (AI_DIR / "nhan_dien_ai", AI_DIR / "smartpkc" / "src"):
    if str(source_dir) not in sys.path:
        sys.path.insert(0, str(source_dir))

from nhan_dien_bien_so import SmartParkingALPR, DetectionResult, draw_annotations  # noqa: E402
from smartpkc.plate_detection import PlateDetector  # noqa: E402

ENTRY_MODEL_PATH = MODEL_DIR / "yolo11n-entry.pt"
PLATE_MODEL_PATH = MODEL_DIR / "plate-yolov9t.onnx"
SLOTS_ROI_FILE = SERVER_DIR / "slots_roi.json"

DEFAULT_SLOTS_ROI: list[list[float]] = [
    [0.04, 0.06, 0.21, 0.42],
    [0.28, 0.06, 0.21, 0.42],
    [0.52, 0.06, 0.21, 0.42],
    [0.75, 0.06, 0.21, 0.42],
]

app = FastAPI(title="HMI + AI Smart Parking (Nhóm 5)")

_ai_lock = threading.Lock()
_infer_lock = threading.Lock()
_dshow_lock = threading.Lock()
_roi_lock = threading.Lock()
_entry_model: Optional[YOLO] = None
_alpr_helper: Optional[SmartParkingALPR] = None
_plate_detector: Optional[PlateDetector] = None
_slots_roi_cache: Optional[list[list[float]]] = None


def load_slots_roi() -> list[list[float]]:
    global _slots_roi_cache
    with _roi_lock:
        if _slots_roi_cache is not None:
            return [list(r) for r in _slots_roi_cache]
        if SLOTS_ROI_FILE.exists():
            try:
                data = json.loads(SLOTS_ROI_FILE.read_text(encoding="utf-8"))
                if isinstance(data, list) and len(data) == 4:
                    _slots_roi_cache = [[float(v) for v in r[:4]] for r in data]
                    return [list(r) for r in _slots_roi_cache]
            except Exception:
                pass
        _slots_roi_cache = [list(r) for r in DEFAULT_SLOTS_ROI]
        return [list(r) for r in _slots_roi_cache]


def save_slots_roi(rois: list[list[float]]) -> list[list[float]]:
    global _slots_roi_cache
    cleaned: list[list[float]] = []
    for r in rois[:4]:
        x = max(0.0, min(0.95, float(r[0])))
        y = max(0.0, min(0.95, float(r[1])))
        w = max(0.05, min(1.0 - x, float(r[2])))
        h = max(0.05, min(1.0 - y, float(r[3])))
        cleaned.append([round(x, 4), round(y, 4), round(w, 4), round(h, 4)])
    while len(cleaned) < 4:
        cleaned.append(list(DEFAULT_SLOTS_ROI[len(cleaned)]))
    with _roi_lock:
        _slots_roi_cache = cleaned
        SLOTS_ROI_FILE.write_text(json.dumps(cleaned, indent=2), encoding="utf-8")
    return [list(r) for r in cleaned]


def get_ai_models() -> tuple[Optional[YOLO], SmartParkingALPR]:
    """Lazy-load custom trained yolo11n-entry.pt and SmartParkingALPR (OCR + fallback)."""
    global _entry_model, _alpr_helper
    with _ai_lock:
        if _entry_model is None and ENTRY_MODEL_PATH.exists():
            _entry_model = YOLO(str(ENTRY_MODEL_PATH))
        if _alpr_helper is None:
            fallback_yolo = MODEL_DIR / "yolo11n.pt"
            if not fallback_yolo.exists():
                fallback_yolo = AI_DIR / "yolov8n.pt"
            _alpr_helper = SmartParkingALPR(
                vehicle_model_path=str(fallback_yolo),
                plate_model_path=None,
            )
        return _entry_model, _alpr_helper


def _read_plate_clean(alpr: SmartParkingALPR, plate_img: np.ndarray) -> tuple[Optional[str], str, float]:
    """Run OCR with alphanumeric allowlist and contrast enhancement for cleaner VN plates."""
    if plate_img.size == 0:
        return None, "", 0.0
    processed = alpr._preprocess_plate(plate_img)
    ocr_results = alpr.reader.readtext(
        processed,
        detail=1,
        paragraph=False,
        allowlist="0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZ-.",
    )
    if not ocr_results:
        return None, "", 0.0
    ocr_results.sort(key=lambda item: (round(item[0][0][1] / 20), item[0][0][0]))
    raw_parts = [res[1] for res in ocr_results]
    confs = [float(res[2]) for res in ocr_results]
    raw_joined = " ".join(raw_parts)
    avg_conf = sum(confs) / len(confs)
    normalized = alpr.normalize_vn_plate(raw_joined)
    return normalized, raw_joined, avg_conf


def recognize_frame(frame: np.ndarray, run_ocr: bool = True) -> tuple[DetectionResult, np.ndarray]:
    """Run trained yolo11n-entry.pt (xe_hoi/xe_tai/bien_so) + EasyOCR on a frame."""
    global _plate_detector
    entry_model, alpr = get_ai_models()

    with _infer_lock:
        v_type: Optional[str] = None
        v_label = "Không xác định"
        v_conf = 0.0
        v_bbox: Optional[tuple[int, int, int, int]] = None
        p_bbox: Optional[tuple[int, int, int, int]] = None
        p_conf_det = 0.0

        if entry_model is not None:
            res_list = entry_model.predict(frame, conf=0.25, verbose=False)
            best_v_area = 0
            for res in res_list:
                for box in res.boxes:
                    cls_id = int(box.cls[0])
                    conf = float(box.conf[0])
                    x1, y1, x2, y2 = map(int, box.xyxy[0].tolist())
                    if cls_id in (0, 1):
                        area = max(0, x2 - x1) * max(0, y2 - y1)
                        if area > best_v_area:
                            best_v_area = area
                            v_type = "oto" if cls_id == 0 else "xe_tai"
                            v_label = "Ô tô" if cls_id == 0 else "Xe tải"
                            v_conf = conf
                            v_bbox = (x1, y1, x2, y2)
                    elif cls_id == 2 and conf > p_conf_det:
                        p_conf_det = conf
                        p_bbox = (x1, y1, x2, y2)

        # Fallback to general ALPR if custom model missed vehicle or plate
        if v_bbox is None:
            fv_type, fv_conf, fv_bbox = alpr.detect_vehicle(frame)
            if fv_bbox is not None:
                v_type = fv_type
                v_label = "Ô tô" if fv_type == "oto" else "Xe tải"
                v_conf = fv_conf
                v_bbox = fv_bbox

        if p_bbox is None:
            if v_bbox is not None:
                vx1, vy1, vx2, vy2 = v_bbox
                roi = frame[vy1:vy2, vx1:vx2]
                ox, oy = vx1, vy1
            else:
                roi = frame
                ox, oy = 0, 0
            if _plate_detector is None and PLATE_MODEL_PATH.is_file():
                _plate_detector = PlateDetector(PLATE_MODEL_PATH)
            rel = None
            if _plate_detector is not None:
                candidates = (box for box in _plate_detector.candidates(roi) if box[1] >= 0.35)
                rel, _ = max(candidates, key=lambda item: item[1], default=(None, 0.0))
            if rel is None:
                rel = alpr._locate_plate_opencv(roi)
            if rel is not None:
                p_bbox = (rel[0] + ox, rel[1] + oy, rel[2] + ox, rel[3] + oy)

        plate_num: Optional[str] = None
        plate_raw = ""
        plate_conf = 0.0
        if run_ocr and p_bbox is not None:
            px1, py1, px2, py2 = p_bbox
            pw, ph = px2 - px1, py2 - py1
            pad_x, pad_y = int(pw * 0.08), int(ph * 0.08)
            h, w = frame.shape[:2]
            cx1, cy1 = max(0, px1 - pad_x), max(0, py1 - pad_y)
            cx2, cy2 = min(w, px2 + pad_x), min(h, py2 + pad_y)
            if cx2 > cx1 and cy2 > cy1:
                plate_num, plate_raw, plate_conf = _read_plate_clean(alpr, frame[cy1:cy2, cx1:cx2])

    det = DetectionResult(
        vehicle_type=v_type,
        vehicle_label=v_label,
        vehicle_conf=v_conf,
        vehicle_bbox=v_bbox,
        plate_number=plate_num,
        plate_raw=plate_raw,
        plate_conf=plate_conf,
        plate_bbox=p_bbox,
    )
    return det, draw_annotations(frame, det)


@dataclass
class CameraSlot:
    cam_id: int
    lock: threading.Lock = field(default_factory=threading.Lock)
    capture: Optional[cv2.VideoCapture] = None
    source: Optional[str] = None
    live_ai: bool = True
    latest_frame: Optional[np.ndarray] = None
    latest_vis: Optional[np.ndarray] = None
    last_det: Optional[DetectionResult] = None
    last_overview: Optional[dict[str, Any]] = None
    latest_result: dict[str, Any] = field(default_factory=lambda: {
        "vehicle_type": None,
        "vehicle_label": "--",
        "vehicle_conf": 0.0,
        "plate_number": None,
        "plate_raw": "",
        "plate_conf": 0.0,
        "slots": [0, 0, 0, 0],
        "empty_count": 4,
        "occupied_count": 0,
        "total_vehicles": 0,
        "updated_at": 0.0,
    })
    running: bool = False


_cameras: dict[int, CameraSlot] = {
    1: CameraSlot(cam_id=1, live_ai=True),
    2: CameraSlot(cam_id=2, live_ai=True),
}


def analyze_overview_frame(frame: np.ndarray) -> dict[str, Any]:
    """Detect all vehicles in the overview camera and map them to the 4 parking slot ROIs."""
    entry_model, alpr = get_ai_models()
    h, w = frame.shape[:2]
    rois = load_slots_roi()
    roi_px = [
        (
            int(r[0] * w),
            int(r[1] * h),
            int((r[0] + r[2]) * w),
            int((r[1] + r[3]) * h),
        )
        for r in rois
    ]

    vehicle_boxes: list[tuple[int, int, int, int, str]] = []
    with _infer_lock:
        if entry_model is not None:
            res = entry_model.predict(frame, imgsz=640, conf=0.22, verbose=False)[0]
            for box in res.boxes:
                cls_id = int(box.cls[0])
                if cls_id in (0, 1):
                    x1, y1, x2, y2 = map(int, box.xyxy[0].tolist())
                    vehicle_boxes.append((x1, y1, x2, y2, "O to" if cls_id == 0 else "Xe tai"))
        else:
            res = alpr.vehicle_model.predict(frame, classes=[2, 5, 7], conf=0.30, verbose=False)[0]
            for box in res.boxes:
                x1, y1, x2, y2 = map(int, box.xyxy[0].tolist())
                vehicle_boxes.append((x1, y1, x2, y2, "Xe"))

        # Crop-level check for any slot that did not get a full-frame hit
        def _box_in_roi(b: tuple[int, int, int, int, str], r: tuple[int, int, int, int]) -> bool:
            bx1, by1, bx2, by2, _ = b
            rx1, ry1, rx2, ry2 = r
            cx, cy = (bx1 + bx2) / 2.0, (by1 + by2) / 2.0
            if rx1 <= cx <= rx2 and ry1 <= cy <= ry2:
                return True
            ix1, iy1 = max(bx1, rx1), max(by1, ry1)
            ix2, iy2 = min(bx2, rx2), min(by2, ry2)
            inter = max(0, ix2 - ix1) * max(0, iy2 - iy1)
            b_area = max(1, (bx2 - bx1) * (by2 - by1))
            return (inter / b_area) >= 0.30

        slots = [0, 0, 0, 0]
        for idx, rbox in enumerate(roi_px):
            if any(_box_in_roi(vb, rbox) for vb in vehicle_boxes):
                slots[idx] = 1
            elif entry_model is not None:
                rx1, ry1, rx2, ry2 = rbox
                rx1, ry1 = max(0, rx1), max(0, ry1)
                rx2, ry2 = min(w, rx2), min(h, ry2)
                if rx2 - rx1 > 20 and ry2 - ry1 > 20:
                    crop = frame[ry1:ry2, rx1:rx2]
                    cres = entry_model.predict(crop, imgsz=320, conf=0.22, verbose=False)[0]
                    for box in cres.boxes:
                        if int(box.cls[0]) in (0, 1):
                            slots[idx] = 1
                            bx1, by1, bx2, by2 = map(int, box.xyxy[0].tolist())
                            vehicle_boxes.append((rx1 + bx1, ry1 + by1, rx1 + bx2, ry1 + by2, "O to" if int(box.cls[0]) == 0 else "Xe tai"))
                            break

    occ_cnt = sum(slots)
    empty_cnt = 4 - occ_cnt
    return {
        "slots": slots,
        "empty_count": empty_cnt,
        "occupied_count": occ_cnt,
        "total_vehicles": max(len(vehicle_boxes), occ_cnt),
        "vehicle_boxes": vehicle_boxes,
        "roi_px": roi_px,
    }


def draw_overview_overlay(frame: np.ndarray, info: dict[str, Any]) -> np.ndarray:
    vis = frame.copy()
    slots = info.get("slots", [0, 0, 0, 0])
    roi_px = info.get("roi_px", [])
    for idx, (rx1, ry1, rx2, ry2) in enumerate(roi_px):
        occ = slots[idx] == 1
        color = (0, 0, 255) if occ else (0, 220, 0)
        cv2.rectangle(vis, (rx1, ry1), (rx2, ry2), color, 2)
        lbl = f"O {idx + 1}: {'CO XE' if occ else 'TRONG'}"
        cv2.putText(vis, lbl, (rx1 + 4, max(22, ry1 + 22)), cv2.FONT_HERSHEY_SIMPLEX, 0.55, color, 2)

    for bx1, by1, bx2, by2, vname in info.get("vehicle_boxes", []):
        cv2.rectangle(vis, (bx1, by1), (bx2, by2), (255, 190, 0), 2)

    banner = f"TRONG: {info.get('empty_count', 4)}/4 | CO XE: {info.get('occupied_count', 0)}/4"
    cv2.rectangle(vis, (8, 8), (340, 38), (15, 23, 42), -1)
    cv2.putText(vis, banner, (16, 30), cv2.FONT_HERSHEY_SIMPLEX, 0.65, (110, 231, 183), 2)
    return vis


def _camera_worker(slot: CameraSlot) -> None:
    """Capture frames at full camera FPS and overlay cached AI boxes without blocking."""
    while slot.running:
        with slot.lock:
            cap = slot.capture
            if cap is None or not cap.isOpened():
                break
            ok, frame = cap.read()
            live_ai = slot.live_ai
            det = slot.last_det
            ov = slot.last_overview
        if not ok or frame is None:
            time.sleep(0.015)
            continue

        if live_ai and slot.cam_id == 2 and ov is not None:
            vis = draw_overview_overlay(frame, ov)
        elif live_ai and det is not None:
            vis = draw_annotations(frame, det)
        else:
            vis = frame

        with slot.lock:
            slot.latest_frame = frame
            slot.latest_vis = vis
        time.sleep(0.005)


def update_camera_overview(slot: CameraSlot, overview: dict[str, Any]) -> dict[str, Any]:
    result = {
        "slots": overview["slots"],
        "empty_count": overview["empty_count"],
        "occupied_count": overview["occupied_count"],
        "total_vehicles": overview["total_vehicles"],
        "updated_at": time.time(),
    }
    slot.last_overview = overview
    slot.latest_result = result
    return result


def _ai_worker(slot: CameraSlot) -> None:
    """Run YOLO + EasyOCR (Cam 1, 10s cooldown after recognizing plate+vehicle) or 4-slot Overview (Cam 2)."""
    cooldown_until = 0.0
    while slot.running:
        with slot.lock:
            live_ai = slot.live_ai
            if not live_ai:
                cooldown_until = 0.0
                frame = None
            elif slot.cam_id == 1 and time.monotonic() < cooldown_until:
                frame = None
            else:
                frame = slot.latest_frame.copy() if slot.latest_frame is not None else None
        if frame is None:
            time.sleep(0.20)
            continue
        try:
            if slot.cam_id == 2:
                ov = analyze_overview_frame(frame)
                with slot.lock:
                    update_camera_overview(slot, ov)
            else:
                det, _ = recognize_frame(frame, run_ocr=True)
                with slot.lock:
                    slot.last_det = det
                    slot.latest_result = {
                        "vehicle_type": det.vehicle_type,
                        "vehicle_label": det.vehicle_label,
                        "vehicle_conf": round(float(det.vehicle_conf), 3),
                        "plate_number": det.plate_number,
                        "plate_raw": det.plate_raw,
                        "plate_conf": round(float(det.plate_conf), 3),
                        "updated_at": time.time(),
                    }
                if det.vehicle_type is not None and det.plate_number:
                    cooldown_until = time.monotonic() + 10.0
        except Exception:
            pass
        time.sleep(0.20)


def _get_slot(cam_id: int) -> CameraSlot:
    if cam_id not in _cameras:
        raise HTTPException(status_code=404, detail=f"Không có camera slot {cam_id}")
    return _cameras[cam_id]


def _encode_jpg_base64(frame: np.ndarray) -> str:
    ok, buf = cv2.imencode(".jpg", frame, [cv2.IMWRITE_JPEG_QUALITY, 88])
    if not ok:
        raise RuntimeError("Không mã hóa được ảnh JPEG")
    return "data:image/jpeg;base64," + base64.b64encode(buf.tobytes()).decode("ascii")


def _list_windows_camera_names() -> list[str]:
    try:
        proc = subprocess.run(
            [
                "powershell",
                "-NoProfile",
                "-Command",
                "Get-PnpDevice -Class Camera,Image -Status OK -ErrorAction SilentlyContinue | Select-Object -ExpandProperty FriendlyName",
            ],
            capture_output=True,
            text=True,
            timeout=4,
            check=False,
        )
        return [line.strip() for line in proc.stdout.splitlines() if line.strip()]
    except Exception:
        return []


class CameraOpenIn(BaseModel):
    source: str = "0"
    live_ai: bool = True


class LiveAiToggleIn(BaseModel):
    enabled: bool


class ImageBase64In(BaseModel):
    image_base64: str


class SlotsRoiIn(BaseModel):
    rois: list[list[float]]


@app.get("/api/ai/slots_roi")
def get_slots_roi() -> dict[str, Any]:
    return {"rois": load_slots_roi()}


@app.post("/api/ai/slots_roi")
def set_slots_roi(body: SlotsRoiIn) -> dict[str, Any]:
    return {"ok": True, "rois": save_slots_roi(body.rois)}


@app.get("/")
def serve_hmi() -> FileResponse:
    return FileResponse(REPO_ROOT / "hmi" / "hmi_servo.html")


@app.get("/api/ai/status")
def ai_status() -> dict[str, Any]:
    return {
        "entry_model_exists": ENTRY_MODEL_PATH.exists(),
        "ai_loaded": _entry_model is not None or _alpr_helper is not None,
        "cameras": {
            cid: {
                "open": slot.capture is not None and slot.capture.isOpened(),
                "source": slot.source,
                "live_ai": slot.live_ai,
            }
            for cid, slot in _cameras.items()
        },
    }


def _open_usb_capture(idx: int) -> tuple[Optional[cv2.VideoCapture], list[str]]:
    """Open a USB camera with widest FOV (1080p/720p/448p 16:9) + high FPS MJPG."""
    mjpg_1920_30 = [
        cv2.CAP_PROP_FOURCC, cv2.VideoWriter_fourcc(*"MJPG"),
        cv2.CAP_PROP_FRAME_WIDTH, 1920,
        cv2.CAP_PROP_FRAME_HEIGHT, 1080,
        cv2.CAP_PROP_FPS, 30,
    ]
    mjpg_1280_30 = [
        cv2.CAP_PROP_FOURCC, cv2.VideoWriter_fourcc(*"MJPG"),
        cv2.CAP_PROP_FRAME_WIDTH, 1280,
        cv2.CAP_PROP_FRAME_HEIGHT, 720,
        cv2.CAP_PROP_FPS, 30,
    ]
    mjpg_800_30 = [
        cv2.CAP_PROP_FOURCC, cv2.VideoWriter_fourcc(*"MJPG"),
        cv2.CAP_PROP_FRAME_WIDTH, 800,
        cv2.CAP_PROP_FRAME_HEIGHT, 448,
        cv2.CAP_PROP_FPS, 30,
    ]
    mjpg_640_30 = [
        cv2.CAP_PROP_FOURCC, cv2.VideoWriter_fourcc(*"MJPG"),
        cv2.CAP_PROP_FRAME_WIDTH, 640,
        cv2.CAP_PROP_FRAME_HEIGHT, 480,
        cv2.CAP_PROP_FPS, 30,
    ]
    mjpg_640_15 = [
        cv2.CAP_PROP_FOURCC, cv2.VideoWriter_fourcc(*"MJPG"),
        cv2.CAP_PROP_FRAME_WIDTH, 640,
        cv2.CAP_PROP_FRAME_HEIGHT, 480,
        cv2.CAP_PROP_FPS, 15,
    ]
    mjpg_320_15 = [
        cv2.CAP_PROP_FOURCC, cv2.VideoWriter_fourcc(*"MJPG"),
        cv2.CAP_PROP_FRAME_WIDTH, 320,
        cv2.CAP_PROP_FRAME_HEIGHT, 240,
        cv2.CAP_PROP_FPS, 15,
    ]
    attempts: list[str] = []
    with _dshow_lock:
        for label, backend, params in (
            ("DSHOW_MJPG_1920x1080_30FPS", cv2.CAP_DSHOW, mjpg_1920_30),
            ("DSHOW_MJPG_1280x720_30FPS", cv2.CAP_DSHOW, mjpg_1280_30),
            ("DSHOW_MJPG_800x448_30FPS", cv2.CAP_DSHOW, mjpg_800_30),
            ("DSHOW_MJPG_640x480_30FPS", cv2.CAP_DSHOW, mjpg_640_30),
            ("DSHOW_MJPG_640x480_15FPS", cv2.CAP_DSHOW, mjpg_640_15),
            ("DSHOW_MJPG_320x240_15FPS", cv2.CAP_DSHOW, mjpg_320_15),
            ("DSHOW_DEFAULT", cv2.CAP_DSHOW, None),
        ):
            try:
                cap = cv2.VideoCapture(idx, backend, params) if params else cv2.VideoCapture(idx, backend)
            except Exception as exc:
                attempts.append(f"{label}: exception({exc})")
                continue
            if not cap.isOpened():
                attempts.append(f"{label}: isOpened=False")
                cap.release()
                continue
            cap.set(cv2.CAP_PROP_BUFFERSIZE, 1)
            cap.set(cv2.CAP_PROP_ZOOM, 0)
            cap.set(cv2.CAP_PROP_PAN, 0)
            cap.set(cv2.CAP_PROP_TILT, 0)
            ok = False
            for _ in range(5):
                ok, _ = cap.read()
                if ok:
                    break
            if ok:
                attempts.append(f"{label}: OK")
                return cap, attempts
            attempts.append(f"{label}: isOpened=True nhưng read()=False")
            cap.release()
    return None, attempts


def _get_dshow_device_names() -> list[str]:
    """Return DirectShow input device names in exact OpenCV index order."""
    coinit = False
    try:
        import comtypes

        comtypes.CoInitialize()
        coinit = True
    except Exception:
        pass
    try:
        from pygrabber.dshow_graph import FilterGraph

        return list(FilterGraph().get_input_devices())
    except Exception:
        return []
    finally:
        if coinit:
            try:
                import comtypes

                comtypes.CoUninitialize()
            except Exception:
                pass


def _list_windows_hardware_cameras() -> list[str]:
    """Return FriendlyNames of real hardware Camera devices (excludes Virtual/Image cams)."""
    try:
        proc = subprocess.run(
            [
                "powershell",
                "-NoProfile",
                "-Command",
                "Get-PnpDevice -Class Camera -Status OK -ErrorAction SilentlyContinue | Select-Object -ExpandProperty FriendlyName",
            ],
            capture_output=True,
            text=True,
            timeout=4,
            check=False,
        )
        return [line.strip() for line in proc.stdout.splitlines() if line.strip()]
    except Exception:
        return []


@app.get("/api/ai/cameras")
def list_cameras() -> dict[str, Any]:
    """List only real plugged-in hardware cameras in exact DirectShow index order."""
    dshow_names = _get_dshow_device_names()
    hw_names = set(_list_windows_hardware_cameras())
    virtual_keywords = ("obs", "virtual", "ivcam", "droidcam", "iriun", "manycam", "snap camera")

    cameras: list[dict[str, Any]] = []
    if dshow_names:
        for idx, name in enumerate(dshow_names):
            low = name.lower()
            is_hw = (name in hw_names) if hw_names else not any(k in low for k in virtual_keywords)
            if not is_hw:
                continue
            is_builtin = any(k in low for k in ("integrated", "built-in", "asus", "laptop", "fhd webcam", "hd webcam"))
            cameras.append({
                "index": idx,
                "name": name,
                "label": f"Cam {idx} · {name}",
                "is_usb": not is_builtin,
            })
        # Put external USB cameras first so Cam 1 & Cam 2 default to the 2 USB cams
        cameras.sort(key=lambda c: (0 if c["is_usb"] else 1, c["index"]))
    else:
        with _dshow_lock:
            for idx in range(6):
                cap = cv2.VideoCapture(idx, cv2.CAP_DSHOW)
                if cap.isOpened():
                    cap.release()
                    cameras.append({"index": idx, "name": f"Camera {idx}", "label": f"Camera {idx}", "is_usb": True})
                else:
                    cap.release()

    return {"cameras": cameras, "device_names": [c["name"] for c in cameras]}


@app.post("/api/ai/cameras/auto_connect")
def auto_connect_cameras() -> dict[str, Any]:
    """Find plugged-in USB/hardware cameras and auto-connect them to Cam 1 and Cam 2."""
    info = list_cameras()
    cams = info["cameras"]
    available_indices = [str(c["index"]) for c in cams]

    # Collect already-running valid sources
    used_sources: set[str] = set()
    for cid, slot in _cameras.items():
        with slot.lock:
            is_alive = slot.running and slot.capture is not None and slot.capture.isOpened()
            if is_alive and slot.source in available_indices:
                used_sources.add(slot.source)
            elif slot.running and slot.source not in available_indices:
                # Camera was unplugged
                slot.running = False
                if slot.capture is not None:
                    slot.capture.release()
                    slot.capture = None
                slot.source = None

    # Auto-assign remaining plugged-in cameras to empty slots (USB cams first)
    for cid in (1, 2):
        slot = _cameras[cid]
        with slot.lock:
            already_open = slot.running and slot.capture is not None and slot.capture.isOpened()
        if already_open:
            continue
        candidate = next((src for src in available_indices if src not in used_sources), None)
        if candidate is None:
            continue
        cap, _ = _open_usb_capture(int(candidate))
        if cap is not None:
            with slot.lock:
                slot.capture = cap
                slot.source = candidate
                slot.live_ai = True
                slot.latest_frame = None
                slot.latest_vis = None
                slot.last_det = None
                slot.last_overview = None
                slot.running = True
            used_sources.add(candidate)
            threading.Thread(target=_camera_worker, args=(slot,), daemon=True).start()
            threading.Thread(target=_ai_worker, args=(slot,), daemon=True).start()

    return {
        "cameras": cams,
        "device_names": info["device_names"],
        "connected": {
            str(cid): {
                "open": slot.running and slot.capture is not None and slot.capture.isOpened(),
                "source": slot.source,
                "live_ai": slot.live_ai,
            }
            for cid, slot in _cameras.items()
        },
    }


@app.post("/api/ai/camera/{cam_id}/open")
def open_camera(cam_id: int, body: CameraOpenIn) -> dict[str, Any]:
    slot = _get_slot(cam_id)
    src = body.source.strip()
    for other_id, other in _cameras.items():
        if other_id != cam_id and other.running and other.source == src:
            raise HTTPException(
                status_code=400,
                detail=f"Camera {src} đang được mở ở Cam {other_id}. Hãy chọn camera khác.",
            )
    idx_or_url: int | str = int(src) if src.isdigit() else src

    slot.running = False
    time.sleep(0.08)
    with slot.lock:
        if slot.capture is not None:
            slot.capture.release()
            slot.capture = None
        attempts: list[str] = []
        if isinstance(idx_or_url, int):
            cap, attempts = _open_usb_capture(idx_or_url)
        else:
            cap = cv2.VideoCapture(idx_or_url)
            if not cap.isOpened():
                attempts.append(f"URL({idx_or_url}): isOpened=False")
                cap.release()
                cap = None
        if cap is None:
            active_others = [
                f"Cam {cid}={c.source}"
                for cid, c in _cameras.items()
                if cid != cam_id and c.running
            ]
            err_msg = (
                f"Không mở được camera: {src} (slot={cam_id}, "
                f"đang mở=[{', '.join(active_others) or 'none'}], "
                f"thử=[{'; '.join(attempts)}])"
            )
            print(f"[CAM {cam_id}] {err_msg}", flush=True)
            raise HTTPException(status_code=400, detail=err_msg)
        slot.capture = cap
        slot.source = src
        slot.live_ai = body.live_ai
        slot.latest_frame = None
        slot.latest_vis = None
        slot.last_det = None
        slot.running = True

    threading.Thread(target=_camera_worker, args=(slot,), daemon=True).start()
    threading.Thread(target=_ai_worker, args=(slot,), daemon=True).start()
    return {"ok": True, "cam_id": cam_id, "source": src, "live_ai": slot.live_ai}


@app.post("/api/ai/camera/{cam_id}/close")
def close_camera(cam_id: int) -> dict[str, Any]:
    slot = _get_slot(cam_id)
    slot.running = False
    time.sleep(0.08)
    with slot.lock:
        if slot.capture is not None:
            slot.capture.release()
            slot.capture = None
        slot.source = None
        slot.latest_frame = None
        slot.latest_vis = None
    return {"ok": True}


@app.post("/api/ai/camera/{cam_id}/live_ai")
def toggle_live_ai(cam_id: int, body: LiveAiToggleIn) -> dict[str, Any]:
    slot = _get_slot(cam_id)
    with slot.lock:
        slot.live_ai = body.enabled
    return {"ok": True, "cam_id": cam_id, "live_ai": slot.live_ai}


@app.get("/api/ai/camera/{cam_id}/latest")
def get_latest_ai(cam_id: int) -> dict[str, Any]:
    slot = _get_slot(cam_id)
    with slot.lock:
        return dict(slot.latest_result)


def _mjpeg_generator(slot: CameraSlot):
    while slot.running:
        with slot.lock:
            frame = slot.latest_vis if slot.latest_vis is not None else slot.latest_frame
        if frame is None:
            time.sleep(0.02)
            continue
        ok_jpg, buf = cv2.imencode(".jpg", frame, [cv2.IMWRITE_JPEG_QUALITY, 82])
        if ok_jpg:
            yield b"--frame\r\nContent-Type: image/jpeg\r\n\r\n" + buf.tobytes() + b"\r\n"
        time.sleep(0.025)


@app.get("/api/ai/camera/{cam_id}/stream")
def stream_camera(cam_id: int) -> StreamingResponse:
    slot = _get_slot(cam_id)
    with slot.lock:
        if slot.capture is None or not slot.capture.isOpened():
            raise HTTPException(status_code=400, detail="Camera chưa được bật")
    return StreamingResponse(
        _mjpeg_generator(slot),
        media_type="multipart/x-mixed-replace; boundary=frame",
    )


@app.post("/api/ai/camera/{cam_id}/recognize")
def recognize_from_camera(cam_id: int) -> dict[str, Any]:
    slot = _get_slot(cam_id)
    with slot.lock:
        frame = slot.latest_frame.copy() if slot.latest_frame is not None else None
    if frame is None:
        raise HTTPException(status_code=400, detail="Camera chưa có khung hình")
    if cam_id == 2:
        overview = analyze_overview_frame(frame)
        visual = draw_overview_overlay(frame, overview)
        with slot.lock:
            slot.latest_vis = visual
            return update_camera_overview(slot, overview)
    det, vis = recognize_frame(frame, run_ocr=True)
    result = {
        "vehicle_type": det.vehicle_type,
        "vehicle_label": det.vehicle_label,
        "vehicle_conf": round(float(det.vehicle_conf), 3),
        "plate_number": det.plate_number,
        "plate_raw": det.plate_raw,
        "plate_conf": round(float(det.plate_conf), 3),
        "image_base64": _encode_jpg_base64(vis),
    }
    with slot.lock:
        slot.latest_vis = vis
        slot.latest_result = {k: v for k, v in result.items() if k != "image_base64"} | {"updated_at": time.time()}
    return result


@app.post("/api/ai/recognize/image")
def recognize_from_image(body: ImageBase64In) -> dict[str, Any]:
    raw = body.image_base64.strip()
    if "," in raw:
        raw = raw.split(",", 1)[1]
    try:
        img_bytes = base64.b64decode(raw)
        arr = np.frombuffer(img_bytes, dtype=np.uint8)
        frame = cv2.imdecode(arr, cv2.IMREAD_COLOR)
    except Exception as exc:
        raise HTTPException(status_code=400, detail=f"Ảnh không hợp lệ: {exc}") from exc
    if frame is None:
        raise HTTPException(status_code=400, detail="Không giải mã được ảnh")
    det, vis = recognize_frame(frame, run_ocr=True)
    return {
        "vehicle_type": det.vehicle_type,
        "vehicle_label": det.vehicle_label,
        "vehicle_conf": round(float(det.vehicle_conf), 3),
        "plate_number": det.plate_number,
        "plate_raw": det.plate_raw,
        "plate_conf": round(float(det.plate_conf), 3),
        "image_base64": _encode_jpg_base64(vis),
    }


if __name__ == "__main__":
    import uvicorn

    uvicorn.run(app, host="127.0.0.1", port=8000)
