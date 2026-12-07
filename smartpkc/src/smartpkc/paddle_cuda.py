from .cuda import onnx_session


class PaddleCudaOCR:
    def __init__(self, detector, recognizer):
        import numpy as np
        import yaml
        from paddlex.inference.models.text_detection.processors import DBPostProcess, DetResizeForTest, NormalizeImage
        from paddlex.inference.models.text_recognition.processors import CTCLabelDecode, OCRReisizeNormImg
        from paddlex.inference.pipelines.components.common.crop_image_regions import CropByPolys

        self.np = np
        self.det = onnx_session(detector / "inference.onnx", "cuda:0")
        self.rec = onnx_session(recognizer / "inference-fixed.onnx", "cuda:0")
        self.det_input = self.det.get_inputs()[0].name
        self.rec_input = self.rec.get_inputs()[0].name
        self.resize = DetResizeForTest(limit_side_len=512, limit_type="max")
        self.normalize = NormalizeImage(mean=[.485, .456, .406], std=[.229, .224, .225],
                                        scale=1 / 255, order="hwc")
        self.boxes = DBPostProcess(thresh=.3, box_thresh=.6, unclip_ratio=1.5)
        self.crop = CropByPolys()
        self.rec_normalize = OCRReisizeNormImg(rec_image_shape=[3, 48, 320])
        config = yaml.safe_load((recognizer / "inference.yml").read_text(encoding="utf-8"))
        self.decode = CTCLabelDecode(character_list=config["PostProcess"]["character_dict"])

    def lines(self, image):
        resized, shapes = self.resize([image])
        tensor = self.np.ascontiguousarray(self.normalize(resized)[0].transpose(2, 0, 1)[None])
        masks = self.det.run(None, {self.det_input: tensor})
        polys, _ = self.boxes(masks, shapes)
        if not len(polys[0]):
            return []
        lines = []
        for polygon, crop in zip(polys[0], self.crop(image, polys[0])):
            tensor = self.rec_normalize.resize_norm_img(crop, 320 / 48)[None]
            logits = self.rec.run(None, {self.rec_input: tensor})
            text, scores = self.decode(logits)
            lines.append((polygon, text[0], scores[0]))
        return lines
