"""Download the PP-OCRv5 ONNX artifacts and prepare the CUDA recognizer."""

from pathlib import Path
from shutil import copyfile


REPO = "nakamura196/ppocrv5-mobile-web-onnx"
REVISION = "dc7e2271c00d961a4c0a38dcebe23beb735ba33e"
DETECTOR = "PP-OCRv5_mobile_det"
RECOGNIZER = "latin_PP-OCRv5_mobile_rec"


def main():
    import onnx
    from huggingface_hub import hf_hub_download

    root = Path(__file__).resolve().parents[2] / "data" / "models" / "paddleocr"
    for name in (DETECTOR, RECOGNIZER):
        target = root / name
        target.mkdir(parents=True, exist_ok=True)
        source = hf_hub_download(REPO, name + ".onnx", revision=REVISION)
        copyfile(source, target / "inference.onnx")
    recognizer = root / RECOGNIZER
    model = onnx.load(recognizer / "inference.onnx")
    for dimension, size in zip(model.graph.input[0].type.tensor_type.shape.dim, (1, 3, 48, 320)):
        dimension.dim_value = size
    onnx.save(onnx.shape_inference.infer_shapes(model), recognizer / "inference-fixed.onnx")


if __name__ == "__main__":
    main()
