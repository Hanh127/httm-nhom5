"""Auto-label toy cars (xe_hoi), trucks (xe_tai), and license plates (bien_so) in `anh/` in YOLO format."""

from __future__ import annotations

import glob
import os
from pathlib import Path

import cv2
import numpy as np
from ultralytics import YOLO

CLASSES = ["xe_hoi", "xe_tai", "bien_so"]
COLORS = {
    0: (0, 220, 0),     # xe_hoi -> green
    1: (0, 165, 255),   # xe_tai -> orange
    2: (255, 50, 255),  # bien_so -> magenta
}


def find_vehicle_bbox(img: np.ndarray, yolo_model: YOLO, is_win_cam: bool) -> tuple[int, int, int, int] | None:
    """Detect the toy vehicle bounding box using YOLO + foreground mask on the wooden board."""
    h, w = img.shape[:2]

    # Build valid search mask (for WIN_ webcam shots, exclude top strip and left electronics wall)
    valid_mask = np.zeros((h, w), dtype=np.uint8)
    if is_win_cam:
        valid_mask[int(h * 0.22):, int(w * 0.28):int(w * 0.90)] = 255
        valid_mask[int(h * 0.74):, :int(w * 0.30)] = 255
        valid_mask[int(h * 0.54):int(h * 0.75), int(w * 0.16):int(w * 0.30)] = 255
    else:
        valid_mask[int(h * 0.08):int(h * 0.95), int(w * 0.05):int(w * 0.95)] = 255

    # 1. Try YOLO (including classes toy cars often trigger: car=2, bus=5, train=6, truck=7, cell phone=67)
    res = yolo_model.predict(img, conf=0.18, verbose=False)[0]
    yolo_candidates = []
    for box in res.boxes:
        cls_id = int(box.cls[0])
        if cls_id not in (2, 5, 6, 7, 67):
            continue
        x1, y1, x2, y2 = map(int, box.xyxy[0].tolist())
        cx, cy = min(w - 1, max(0, (x1 + x2) // 2)), min(h - 1, max(0, (y1 + y2) // 2))
        area = (x2 - x1) * (y2 - y1)
        if valid_mask[cy, cx] > 0 and 0.018 * w * h < area < 0.65 * w * h:
            yolo_candidates.append((area, (x1, y1, x2, y2)))

    # 2. Foreground segmentation in valid_mask
    hsv = cv2.cvtColor(img, cv2.COLOR_BGR2HSV)
    _, s_ch, v_ch = cv2.split(hsv)

    fg_mask = ((s_ch > 72) | (v_ch < 68) | ((v_ch > 210) & (s_ch < 45))).astype(np.uint8) * 255
    fg_mask = cv2.bitwise_and(fg_mask, valid_mask)

    kernel = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (15, 15))
    fg_clean = cv2.morphologyEx(fg_mask, cv2.MORPH_CLOSE, kernel)
    fg_clean = cv2.morphologyEx(fg_clean, cv2.MORPH_OPEN, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (9, 9)))

    contours, _ = cv2.findContours(fg_clean, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    best_fg = None
    best_score = 0.0
    for cnt in contours:
        x, y, bw, bh = cv2.boundingRect(cnt)
        area = bw * bh
        if area < 0.015 * w * h or area > 0.60 * w * h:
            continue
        crop_v = v_ch[y:y + bh, x:x + bw]
        dark_ratio = float(np.mean(crop_v < 75))
        if dark_ratio < 0.04:
            continue
        if area > best_score:
            best_score = area
            best_fg = (x, y, x + bw, y + bh)

    if yolo_candidates and best_fg is not None:
        # Pick largest YOLO candidate if its IoU with best_fg is decent, else merge/pick best_fg
        yolo_candidates.sort(reverse=True)
        yx1, yy1, yx2, yy2 = yolo_candidates[0][1]
        fx1, fy1, fx2, fy2 = best_fg
        ix1, iy1 = max(yx1, fx1), max(yy1, fy1)
        ix2, iy2 = min(yx2, fx2), min(yy2, fy2)
        inter = max(0, ix2 - ix1) * max(0, iy2 - iy1)
        union = (yx2 - yx1) * (yy2 - yy1) + (fx2 - fx1) * (fy2 - fy1) - inter
        if union > 0 and inter / union > 0.45:
            return (min(yx1, fx1), min(yy1, fy1), max(yx2, fx2), max(yy2, fy2))
        return best_fg

    if best_fg is not None:
        return best_fg
    if yolo_candidates:
        yolo_candidates.sort(reverse=True)
        return yolo_candidates[0][1]
    return None


def classify_vehicle(img: np.ndarray, bbox: tuple[int, int, int, int]) -> int:
    """Return 1 (xe_tai) for the yellow/orange truck, 0 (xe_hoi) for cars."""
    x1, y1, x2, y2 = bbox
    crop = img[y1:y2, x1:x2]
    hsv = cv2.cvtColor(crop, cv2.COLOR_BGR2HSV)
    h, s, v = cv2.split(hsv)
    # Yellow/orange truck body mask
    yellow_orange = (h >= 14) & (h <= 28) & (s >= 115) & (v >= 115)
    ratio = float(np.mean(yellow_orange))
    return 1 if ratio >= 0.22 else 0


def find_plate_bbox(img: np.ndarray, v_bbox: tuple[int, int, int, int]) -> tuple[int, int, int, int] | None:
    """Locate the white printed license plate inside the vehicle bbox via local digit-stroke grouping."""
    h_img, w_img = img.shape[:2]
    vx1, vy1, vx2, vy2 = v_bbox
    vw, vh = vx2 - vx1, vy2 - vy1
    pad_x, pad_y = int(vw * 0.03), int(vh * 0.03)
    sx1, sy1 = max(0, vx1 - pad_x), max(0, vy1 - pad_y)
    sx2, sy2 = min(w_img, vx2 + pad_x), min(h_img, vy2 + pad_y)

    crop = img[sy1:sy2, sx1:sx2]
    if crop.size == 0:
        return None
    cw, ch = sx2 - sx1, sy2 - sy1

    gray = cv2.cvtColor(crop, cv2.COLOR_BGR2GRAY)
    hsv = cv2.cvtColor(crop, cv2.COLOR_BGR2HSV)
    _, s_ch, _ = cv2.split(hsv)

    # Adaptive threshold finds dark printed characters on light plate regardless of shadow
    at = cv2.adaptiveThreshold(gray, 255, cv2.ADAPTIVE_THRESH_GAUSSIAN_C, cv2.THRESH_BINARY_INV, 21, 10)
    num, labels, stats, _ = cv2.connectedComponentsWithStats(at)
    char_mask = np.zeros_like(at)
    for i in range(1, num):
        _, _, comp_w, comp_h, area = stats[i]
        if 2 < comp_w < vw * 0.18 and 4 < comp_h < vh * 0.14 and 8 < area < vw * vh * 0.015:
            char_mask[labels == i] = 255

    kx, ky = max(6, vw // 20), max(3, vh // 36)
    merged = cv2.dilate(char_mask, cv2.getStructuringElement(cv2.MORPH_RECT, (kx, ky)))
    contours, _ = cv2.findContours(merged, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)

    best_plate = None
    best_score = 0.0

    for cnt in contours:
        x, y, pw, ph = cv2.boundingRect(cnt)
        if pw < vw * 0.16 or pw > vw * 0.72 or ph < vh * 0.08 or ph > vh * 0.40:
            continue
        aspect = pw / float(max(1, ph))
        if not (1.0 <= aspect <= 3.8):
            continue

        # White paper plate must have reasonable brightness and low-to-medium saturation
        mean_v = float(np.mean(gray[y:y + ph, x:x + pw]))
        mean_s = float(np.mean(s_ch[y:y + ph, x:x + pw]))
        if mean_v < 75 or mean_s > 95:
            continue

        y_center_rel = (y + ph / 2) / float(max(1, ch))
        pos_weight = 2.5 if y_center_rel > 0.48 else 0.35
        score = (pw * ph) * pos_weight * (mean_v / 128.0)
        if score > best_score:
            best_score = score
            # Add tiny padding around digit block to cover full white plate border
            px_pad, py_pad = max(3, int(pw * 0.06)), max(3, int(ph * 0.08))
            bx1 = max(0, sx1 + x - px_pad)
            by1 = max(0, sy1 + y - py_pad)
            bx2 = min(w_img, sx1 + x + pw + px_pad)
            by2 = min(h_img, sy1 + y + ph + py_pad)
            best_plate = (bx1, by1, bx2, by2)

    return best_plate


def to_yolo_line(cls_id: int, bbox: tuple[int, int, int, int], img_w: int, img_h: int) -> str:
    x1, y1, x2, y2 = bbox
    xc = ((x1 + x2) / 2.0) / img_w
    yc = ((y1 + y2) / 2.0) / img_h
    bw = (x2 - x1) / float(img_w)
    bh = (y2 - y1) / float(img_h)
    return f"{cls_id} {xc:.6f} {yc:.6f} {bw:.6f} {bh:.6f}"


def main() -> None:
    anh_dir = Path("anh")
    labels_dir = anh_dir / "labels"
    preview_dir = Path("anh_preview")
    labels_dir.mkdir(parents=True, exist_ok=True)
    preview_dir.mkdir(parents=True, exist_ok=True)

    # Save classes.txt and data.yaml for YOLO training / LabelImg
    (anh_dir / "classes.txt").write_text("\n".join(CLASSES) + "\n", encoding="utf-8")
    (anh_dir / "data.yaml").write_text(
        f"path: {anh_dir.resolve().as_posix()}\n"
        f"train: .\n"
        f"val: .\n"
        f"names:\n"
        f"  0: xe_hoi\n"
        f"  1: xe_tai\n"
        f"  2: bien_so\n",
        encoding="utf-8",
    )

    yolo_model = YOLO("yolov8n.pt")
    img_paths = sorted(glob.glob(str(anh_dir / "*.jpg")))

    stats = {"total": len(img_paths), "xe_hoi": 0, "xe_tai": 0, "bien_so": 0, "missed_vehicle": 0}

    for idx, img_path in enumerate(img_paths):
        img = cv2.imread(img_path)
        if img is None:
            continue
        h, w = img.shape[:2]
        stem = Path(img_path).stem
        is_win_cam = stem.startswith("WIN_")

        lines: list[str] = []
        vis = img.copy()

        v_bbox = find_vehicle_bbox(img, yolo_model, is_win_cam)
        if v_bbox is not None:
            v_cls = classify_vehicle(img, v_bbox)
            stats[CLASSES[v_cls]] += 1
            lines.append(to_yolo_line(v_cls, v_bbox, w, h))
            cv2.rectangle(vis, (v_bbox[0], v_bbox[1]), (v_bbox[2], v_bbox[3]), COLORS[v_cls], 2)
            cv2.putText(vis, CLASSES[v_cls], (v_bbox[0], max(20, v_bbox[1] - 8)),
                        cv2.FONT_HERSHEY_SIMPLEX, 0.8, COLORS[v_cls], 2)

            p_bbox = find_plate_bbox(img, v_bbox)
            if p_bbox is not None:
                stats["bien_so"] += 1
                lines.append(to_yolo_line(2, p_bbox, w, h))
                cv2.rectangle(vis, (p_bbox[0], p_bbox[1]), (p_bbox[2], p_bbox[3]), COLORS[2], 2)
                cv2.putText(vis, "bien_so", (p_bbox[0], max(20, p_bbox[1] - 6)),
                            cv2.FONT_HERSHEY_SIMPLEX, 0.65, COLORS[2], 2)
        else:
            stats["missed_vehicle"] += 1

        (labels_dir / f"{stem}.txt").write_text("\n".join(lines) + ("\n" if lines else ""), encoding="utf-8")
        # Also write .txt next to images for LabelImg compatibility
        (anh_dir / f"{stem}.txt").write_text("\n".join(lines) + ("\n" if lines else ""), encoding="utf-8")
        cv2.imwrite(str(preview_dir / f"{stem}.jpg"), vis)

    print("Auto-labeling completed:", stats)


if __name__ == "__main__":
    main()
