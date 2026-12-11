import threading

from .automatic import Detectors, area, expand, intersection


class AutoLabeler:
    def __init__(self, model_dir, device="cpu"):
        self.model_dir = model_dir
        self.device = device
        self.lock = threading.Lock()
        self.detectors = None

    def suggest(self, image_path, classes, existing):
        import cv2
        import numpy as np

        frame = cv2.imdecode(np.fromfile(image_path, dtype=np.uint8), cv2.IMREAD_COLOR)
        if frame is None:
            raise ValueError("Không đọc được ảnh để tự đánh nhãn.")
        with self.lock:
            if self.detectors is None:
                if any(not (self.model_dir / name).is_file() for name in ("yolo11n.pt", "plate-yolov9t.onnx")):
                    raise RuntimeError("Thiếu mô hình tự đánh nhãn trong data/models.")
                self.detectors = Detectors(self.model_dir, self.device)
            return self.detect(frame, classes, existing)

    def detect(self, frame, classes, existing):
        height, width = frame.shape[:2]
        ids = {name: index for index, name in classes.items()}
        vehicle_classes = {coco: ids[name] for coco, name in ((2, "xe_hoi"), (7, "xe_tai"))
                           if name in ids}
        by_vehicle = set(vehicle_classes.values())
        cars = [(int(box["left"] * width), int(box["top"] * height),
                 int(box["right"] * width), int(box["bottom"] * height))
                for box in existing if box["class"] in by_vehicle]
        suggestions = []

        def normalized(cls, box, score):
            a, b, c, d = box
            return {"class": cls, "name": classes[cls], "confidence": round(score, 2),
                    "left": max(0, a / width), "top": max(0, b / height),
                    "right": min(1, c / width), "bottom": min(1, d / height)}

        if vehicle_classes:
            detections = self.detectors.vehicle_model.predict(
                frame, imgsz=640, classes=list(vehicle_classes), conf=0.40, device=self.device, verbose=False,
            )[0].boxes
            for coords, cls, score in zip(detections.xyxy.tolist(), detections.cls.tolist(), detections.conf.tolist()):
                box = tuple(round(value) for value in coords)
                if area(box):
                    suggestions.append(normalized(vehicle_classes[int(cls)], box, score))
                    if not any(intersection(box, known) >= 0.5 * min(area(known), area(box)) for known in cars):
                        cars.append(box)

        if "bien_so" in ids:
            plates = list(self.detectors.plate_candidates(frame))
            for car in cars[:12]:
                a, b, c, d = expand(car, width, height, 0.10)
                for (x, y, u, v), score in self.detectors.plate_candidates(frame[b:d, a:c]):
                    plates.append(((x + a, y + b, u + a, v + b), score))
            chosen = []
            for box, score in sorted(plates, key=lambda item: -item[1]):
                if score < 0.30 or area(box) > 0.15 * height * width:
                    continue
                if cars and not any(intersection(box, expand(car, width, height, 0.10)) >= 0.65 * area(box)
                                    and area(box) <= 0.45 * area(car) for car in cars):
                    continue
                if any(intersection(box, previous) >= 0.55 * min(area(box), area(previous)) for previous in chosen):
                    continue
                chosen.append(box)
                suggestions.append(normalized(ids["bien_so"], box, score))
        return suggestions
