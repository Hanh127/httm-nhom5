import os
import re
from pathlib import Path

from .vision import PREFIX_PATTERN, SUFFIX_PATTERN, normalize_plate, plate_text


MIN_LINE_CONFIDENCE = 0.92
MODEL_DIRECTORY = Path(__file__).resolve().parents[2] / "data" / "models" / "paddleocr"


class PlateTextReader:
    def __init__(self, device="cpu"):
        self.engine = None
        self.device = device

    def load(self):
        if self.engine is None:
            detector = MODEL_DIRECTORY / "PP-OCRv5_mobile_det"
            recognizer = MODEL_DIRECTORY / "latin_PP-OCRv5_mobile_rec"
            required = ("inference.json", "inference.pdiparams", "inference.yml")
            if any(not (folder / name).is_file() for folder in (detector, recognizer) for name in required):
                raise RuntimeError("Thiếu trọng số PaddleOCR trong data/models/paddleocr.")
            os.environ.setdefault("PADDLE_PDX_DISABLE_MODEL_SOURCE_CHECK", "True")
            if self.device == "cuda:0":
                from .paddle_cuda import PaddleCudaOCR

                self.engine = PaddleCudaOCR(detector, recognizer)
                return
            from paddleocr import PaddleOCR

            self.engine = PaddleOCR(
                text_detection_model_name=detector.name,
                text_detection_model_dir=str(detector),
                text_recognition_model_name=recognizer.name,
                text_recognition_model_dir=str(recognizer),
                use_doc_orientation_classify=False, use_doc_unwarping=False,
                use_textline_orientation=False, device="cpu", cpu_threads=2, enable_mkldnn=False,
            )

    def read(self, cv2, crop):
        height, width = crop.shape[:2]
        if min(height, width) < 8:
            return None
        self.load()
        scale = min(512 / max(height, width), max(2, 240 / max(height, width)))
        image = cv2.resize(crop, None, fx=scale, fy=scale, interpolation=cv2.INTER_CUBIC)
        if self.device == "cuda:0":
            return parse_lines(self.engine.lines(image), image.shape[1])
        for result in self.engine.predict(image, text_det_limit_type="max", text_det_limit_side_len=512):
            lines = zip(result["rec_polys"], result["rec_texts"], result["rec_scores"])
            return parse_lines(lines, image.shape[1])
        return None


def parse_lines(lines, width):
    tokens = []
    for corners, raw, confidence in lines:
        if confidence >= MIN_LINE_CONFIDENCE:
            x = sum(point[0] for point in corners) / len(corners)
            y = sum(point[1] for point in corners) / len(corners)
            tokens.append((plate_text(raw), x, y))
    readings = {plate for text, _, _ in tokens if (plate := normalize_plate(text))}
    for prefix, x, y in tokens:
        if re.fullmatch(PREFIX_PATTERN, prefix):
            for suffix, sx, sy in tokens:
                if sy > y and abs(x - sx) < width * 0.35 and re.fullmatch(SUFFIX_PATTERN, suffix):
                    readings.add(normalize_plate(prefix + suffix))
    return next(iter(readings)) if len(readings) == 1 else None
