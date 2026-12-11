"""Replay the four supplied screenshots through the HMI image and overview code."""

import argparse
import json
import sys
from pathlib import Path
from unittest.mock import patch

import cv2
import numpy as np

TEST_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(TEST_DIR.parent))
import hmi_ai_server as hmi  # noqa: E402
from smartpkc.automatic import area, intersection  # noqa: E402


def iou(first, second):
    if second is None:
        return 0.0
    overlap = intersection(first, second)
    return overlap / (area(first) + area(second) - overlap)


def relative(box, origin):
    x, y = origin
    left, top, right, bottom = box
    return left - x, top - y, right - x, bottom - y


def check_entry(frame, objects, origin):
    vehicle, plate = objects
    result, _ = hmi.recognize_frame(frame)
    vehicle_iou = iou(relative(vehicle["xyxy"], origin), result.vehicle_bbox)
    plate_iou = iou(relative(plate["xyxy"], origin), result.plate_bbox)
    return {
        "vehicle_type": result.vehicle_type,
        "vehicle_score": round(result.vehicle_conf, 3),
        "vehicle_iou": round(vehicle_iou, 3),
        "vehicle_pass": result.vehicle_type == "oto" and vehicle_iou >= 0.5,
        "plate_iou": round(plate_iou, 3),
        "plate_box_pass": plate_iou >= 0.5,
        "expected_plate": plate["plate_number"],
        "plate_number": result.plate_number,
        "ocr_raw": result.plate_raw,
        "ocr_score": round(result.plate_conf, 3),
        "ocr_pass": result.plate_number == plate["plate_number"],
    }


def check_overview(frame, case):
    left, top, right, bottom = case["camera_frame"]
    width, height = right - left, bottom - top
    rois = [[(x - left) / width, (y - top) / height, (u - x) / width, (v - y) / height]
            for x, y, u, v in case["slot_regions"]]
    with patch.object(hmi, "load_slots_roi", return_value=rois):
        result = hmi.analyze_overview_frame(frame[top:bottom, left:right])
    predicted = [box[:4] for box in result["vehicle_boxes"]]
    expected = [relative(item["xyxy"], (left, top)) for item in case["objects"]]
    pairs = sorted(((iou(actual, match), i, j) for i, actual in enumerate(predicted)
                    for j, match in enumerate(expected)), reverse=True)
    matched_predictions, matched_labels = set(), set()
    for score, i, j in pairs:
        if score >= 0.5 and i not in matched_predictions and j not in matched_labels:
            matched_predictions.add(i)
            matched_labels.add(j)
    return {
        "vehicles_expected": len(expected),
        "vehicles_predicted": len(predicted),
        "vehicles_matched": len(matched_labels),
        "slots_predicted": result["slots"],
        "pass": len(matched_labels) == len(expected) == len(predicted),
    }


def check_case(case, directory):
    frame = cv2.imdecode(np.frombuffer((directory / case["image"]).read_bytes(), dtype=np.uint8),
                         cv2.IMREAD_COLOR)
    if frame is None:
        raise ValueError(f"Không đọc được ảnh {case['image']}")
    if case["category"] == "entry_camera":
        left, top, right, bottom = case["camera_frame"]
        full = check_entry(frame, case["objects"], (0, 0))
        camera = check_entry(frame[top:bottom, left:right], case["objects"], (left, top))
        passed = all(view[key] for view in (full, camera)
                     for key in ("vehicle_pass", "plate_box_pass", "ocr_pass"))
        return {"full": full, "camera": camera, "pass": passed}
    if case["category"] == "overview_camera":
        return check_overview(frame, case)
    result, _ = hmi.recognize_frame(frame)
    return {"vehicle_type": result.vehicle_type, "plate_box": result.plate_bbox,
            "plate_number": result.plate_number, "ocr_raw": result.plate_raw,
            "pass": result.vehicle_bbox is None and result.plate_bbox is None and not result.plate_number}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--report", type=Path, help="Lưu kết quả JSON vào tệp này.")
    args = parser.parse_args()
    directory = TEST_DIR / "fixtures"
    cases = json.loads((directory / "annotations.json").read_text(encoding="utf-8"))
    results = [{"image": case["image"], **check_case(case, directory)} for case in cases]
    report = json.dumps(results, ensure_ascii=False, indent=2)
    if args.report:
        args.report.write_text(report + "\n", encoding="utf-8")
    print(report)
    return 0 if all(result["pass"] for result in results) else 1


if __name__ == "__main__":
    sys.exit(main())
