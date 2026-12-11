from .cuda import onnx_session


class PlateDetector:
    """Run the end-to-end plate-yolov9t ONNX export and map boxes to the input frame."""

    def __init__(self, weights, device="cpu"):
        import cv2
        import numpy as np

        self.cv2 = cv2
        self.np = np
        self.session = onnx_session(weights, device)
        model_input = self.session.get_inputs()[0]
        self.input_name = model_input.name
        self.size = model_input.shape[-1]

    def candidates(self, frame):
        height, width = frame.shape[:2]
        if min(height, width) < 2:
            return
        size = self.size
        scale = min(size / width, size / height)
        scaled_w = max(1, round(width * scale))
        scaled_h = max(1, round(height * scale))
        left, top = (size - scaled_w) // 2, (size - scaled_h) // 2
        canvas = self.np.full((size, size, 3), 114, dtype=self.np.uint8)
        canvas[top:top + scaled_h, left:left + scaled_w] = self.cv2.resize(frame, (scaled_w, scaled_h))
        blob = self.cv2.dnn.blobFromImage(canvas, 1 / 255, swapRB=True)
        rows = self.session.run(None, {self.input_name: blob})[0]
        for _, x, y, right, bottom, _, score in rows:
            if score < 0.22:
                continue
            box = (max(0, round((x - left) / scale)), max(0, round((y - top) / scale)),
                   min(width, round((right - left) / scale)), min(height, round((bottom - top) / scale)))
            if box[0] < box[2] and box[1] < box[3]:
                yield box, float(score)
