import json
import math
import threading

import yaml


IMAGE_TYPES = {".jpg", ".jpeg", ".png", ".webp"}
REVIEW_STATES = {"pending", "correct", "fix"}


class Dataset:
    def __init__(self, directory, review_file):
        self.directory = directory.resolve()
        self.review_file = review_file
        self.labels_dir = review_file.with_name("dataset-labels")
        self.lock = threading.Lock()
        self.images = sorted(path for path in self.directory.iterdir()
                             if path.suffix.lower() in IMAGE_TYPES and path.is_file()
                             and self.directory in path.resolve().parents)
        spec_path = self.directory / "data.yaml"
        spec = yaml.safe_load(spec_path.read_text(encoding="utf-8-sig")) if spec_path.is_file() else {}
        names = (spec or {}).get("names", {})
        self.names = dict(enumerate(names)) if isinstance(names, list) else (names or {})
        self.reviews = json.loads(review_file.read_text(encoding="utf-8")) if review_file.is_file() else {}

    def image(self, index):
        if 0 <= index < len(self.images):
            path = self.images[index].resolve()
            if self.directory in path.parents and path.is_file():
                return path
        return None

    def annotation(self, index, image, *, original=False):
        corrected = self.labels_dir / image.with_suffix(".txt").name
        sidecar = image.with_suffix(".txt")
        nested = self.directory / "labels" / sidecar.name
        sources = [path for path in (sidecar, nested)
                   if path.is_file() and self.directory in path.resolve().parents]
        using_correction = not original and corrected.is_file()
        if using_correction:
            sources = [corrected]
        issues = []
        boxes = []
        if not sources:
            issues.append("Thiếu tệp nhãn")
        else:
            rows = sources[0].read_text(encoding="utf-8-sig").splitlines()
            if len(sources) == 2 and rows != sources[1].read_text(encoding="utf-8-sig").splitlines():
                issues.append("Hai bản nhãn có nội dung khác nhau")
            for number, row in enumerate(rows, 1):
                if not row.strip():
                    continue
                try:
                    cls, x, y, width, height = row.split()
                    cls = int(cls)
                    x, y, width, height = map(float, (x, y, width, height))
                    left, top, right, bottom = x - width / 2, y - height / 2, x + width / 2, y + height / 2
                    if (not all(map(math.isfinite, (left, top, right, bottom)))
                            or not (-0.001 <= left < right <= 1.001 and -0.001 <= top < bottom <= 1.001)
                            or cls not in self.names):
                        raise ValueError()
                    boxes.append({"class": cls, "name": self.names[cls], "left": max(0, left),
                                  "top": max(0, top), "right": min(1, right), "bottom": min(1, bottom)})
                except ValueError:
                    issues.append(f"Dòng {number} có lớp hoặc tọa độ không hợp lệ")
        return {"id": index, "name": image.name, "boxes": boxes, "issues": issues,
                "review": self.reviews.get(image.name, "pending"), "corrected": using_correction}

    def list_images(self):
        with self.lock:
            return [self.annotation(index, path) for index, path in enumerate(self.images)]

    def review(self, image, status):
        if not isinstance(status, str) or status not in REVIEW_STATES:
            raise ValueError("Trạng thái rà soát không hợp lệ.")
        with self.lock:
            updated = {**self.reviews, image.name: status}
            scratch = self.review_file.with_suffix(".tmp")
            scratch.write_text(json.dumps(updated, ensure_ascii=False, indent=2), encoding="utf-8")
            scratch.replace(self.review_file)
            self.reviews = updated

    def save_labels(self, image, boxes):
        if not isinstance(boxes, list) or len(boxes) > 80:
            raise ValueError("Danh sách khung nhãn không hợp lệ.")
        rows = []
        for box in boxes:
            if not isinstance(box, dict) or type(box.get("class")) is not int or box["class"] not in self.names:
                raise ValueError("Lớp nhãn không hợp lệ.")
            edges = [box.get(key) for key in ("left", "top", "right", "bottom")]
            if any(type(number) not in (int, float) or not 0 <= number <= 1 for number in edges):
                raise ValueError("Tọa độ phải nằm trong ảnh.")
            left, top, right, bottom = edges
            if right - left < 0.001 or bottom - top < 0.001:
                raise ValueError("Khung nhãn quá nhỏ hoặc không hợp lệ.")
            x, y, w, h = (left + right) / 2, (top + bottom) / 2, right - left, bottom - top
            rows.append(f"{box['class']} {x:.6f} {y:.6f} {w:.6f} {h:.6f}\n")
        with self.lock:
            self.labels_dir.mkdir(exist_ok=True)
            path = self.labels_dir / image.with_suffix(".txt").name
            temp = path.with_suffix(".tmp")
            temp.write_text("".join(rows), encoding="utf-8")
            temp.replace(path)
