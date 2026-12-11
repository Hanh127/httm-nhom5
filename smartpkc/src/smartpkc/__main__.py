import argparse
import ipaddress
import json
import logging
import shutil
import threading
import time
from pathlib import Path
from urllib.parse import urlsplit

from flask import Flask, Response, abort, jsonify, redirect, request, send_file, send_from_directory

from .automatic import AutomaticReader
from .autolabel import AutoLabeler
from .dataset import Dataset
from .plate_text_reader import PlateTextReader
from .parking import CAPACITY, Parking
from .transport import SerialBridge
from .vision import OCRCamera, normalize_plate


def create_app(parking, dataset=None, labeler=None):
    app = Flask(__name__, static_url_path="/assets")
    app.config["MAX_CONTENT_LENGTH"] = 8192
    scans = [threading.Lock() for _ in parking.cameras]
    scan_results = [None for _ in parking.cameras]

    @app.before_request
    def protect_admin():
        if request.path not in ("/web", "/diagnostics", "/labels") and not request.path.startswith("/api/admin/"):
            return
        host = urlsplit(request.host_url).hostname
        if request.remote_addr not in ("127.0.0.1", "::1") or host not in ("127.0.0.1", "localhost", "::1"):
            abort(403)
        if request.method == "POST":
            origin = request.headers.get("Origin")
            if origin and origin != request.host_url.rstrip("/"):
                abort(403)
            if not request.is_json:
                abort(415)

    @app.after_request
    def prevent_cache(response):
        if request.path.startswith("/api/") or request.path in ("/web", "/diagnostics", "/labels"):
            response.headers["Cache-Control"] = "no-store"
        return response

    @app.get("/")
    def root():
        return redirect("/web" if request.remote_addr in ("127.0.0.1", "::1") else "/app/")

    @app.get("/web")
    def web():
        return send_from_directory(app.static_folder, "web.html")

    @app.get("/diagnostics")
    def diagnostics_page():
        return send_from_directory(app.static_folder, "diagnostics.html")

    @app.get("/labels")
    def labels_page():
        return send_from_directory(app.static_folder, "labels.html")

    @app.get("/api/admin/dataset")
    def dataset_images():
        return jsonify(images=dataset.list_images() if dataset else [], configured=dataset is not None,
                       classes=[{"id": key, "name": name} for key, name in sorted(dataset.names.items())]
                       if dataset else [])

    @app.get("/api/admin/dataset/<int:index>/image")
    def dataset_image(index):
        image = dataset.image(index) if dataset else None
        if image is None:
            abort(404)
        return send_file(image)

    @app.post("/api/admin/dataset/<int:index>/review")
    def dataset_review(index):
        image = dataset.image(index) if dataset else None
        if image is None:
            abort(404)
        dataset.review(image, body().get("status"))
        return jsonify(ok=True)

    @app.get("/api/admin/dataset/<int:index>/labels/original")
    def dataset_original_labels(index):
        image = dataset.image(index) if dataset else None
        if image is None:
            abort(404)
        return jsonify(dataset.annotation(index, image, original=True))

    @app.post("/api/admin/dataset/<int:index>/labels")
    def dataset_save_labels(index):
        image = dataset.image(index) if dataset else None
        if image is None:
            abort(404)
        dataset.save_labels(image, body().get("boxes"))
        return jsonify(dataset.annotation(index, image))

    @app.post("/api/admin/dataset/<int:index>/suggest")
    def dataset_suggest_labels(index):
        image = dataset.image(index) if dataset else None
        if image is None:
            abort(404)
        if labeler is None:
            return jsonify(error="Chưa cấu hình mô hình tự đánh nhãn."), 503
        current = dataset.annotation(index, image)
        try:
            proposals = labeler.suggest(image, dataset.names, current["boxes"])
        except RuntimeError as error:
            logging.exception("Could not generate label suggestions")
            return jsonify(error=str(error)), 503
        return jsonify(boxes=proposals)

    @app.get("/app/")
    def mobile():
        return send_from_directory(app.static_folder, "mobile.html")

    @app.get("/app/sw.js")
    def service_worker():
        return send_from_directory(app.static_folder, "sw.js", mimetype="application/javascript")

    @app.get("/api/status")
    def public_status():
        return jsonify(parking.snapshot())

    @app.get("/api/admin/status")
    def admin_status():
        state = parking.snapshot(admin=True)
        state["recognition"] = [automatic_status(camera) for camera in parking.cameras]
        state["camera_online"] = [camera.diagnostics()["online"] for camera in parking.cameras]
        if parking.overview:
            state["overview"] = parking.overview.diagnostics()
        return jsonify(state)

    def automatic_status(camera):
        automatic = getattr(camera, "automatic", None)
        return automatic.diagnostics() if automatic else None

    @app.get("/api/admin/diagnostics")
    def diagnostics_status():
        with parking.lock:
            status = parking.status if parking.fresh() else None
            esp = {"online": status is not None}
            if status is not None:
                esp.update(free=status["free"], uptime=status.get("up"),
                           age_ms=round((time.monotonic() - parking.status_at) * 1000),
                           slots=status["s"], gates=status["g"])
        cameras = []
        for lane, camera in enumerate(parking.cameras):
            cameras.append({**camera.diagnostics(), "test": scan_results[lane],
                            "role": parking.camera_roles[lane],
                            "automatic": automatic_status(camera),
                            "usb_index": camera.source if isinstance(camera.source, int) else None})
            overview = getattr(camera, "overview", None)
            if overview:
                cameras[-1]["overview"] = overview.diagnostics()
        return jsonify(demo=parking.demo, esp=esp, cameras=cameras)

    @app.get("/api/admin/cameras/<int:lane>.jpg")
    def preview(lane):
        if not 0 <= lane < len(parking.cameras):
            abort(404)
        frame = parking.cameras[lane].preview()
        if frame is None:
            abort(503)
        return Response(frame, mimetype="image/jpeg")

    @app.get("/api/admin/cameras/<int:lane>/stream")
    def camera_stream(lane):
        if not 0 <= lane < len(parking.cameras):
            abort(404)
        camera = parking.cameras[lane]
        return Response(camera.multipart_preview(), mimetype="multipart/x-mixed-replace; boundary=frame")

    @app.post("/api/admin/cameras/<int:lane>/ocr")
    def diagnostic_ocr(lane):
        if not 0 <= lane < len(parking.cameras):
            abort(404)
        if parking.camera_roles[lane] == "overview":
            return jsonify(error="Camera này dùng để quan sát toàn cảnh."), 400
        if not scans[lane].acquire(blocking=False):
            return jsonify(error="Camera đang chạy thử OCR."), 409
        try:
            start = time.monotonic()
            try:
                plate = parking.cameras[lane].read_plate()
                error = None
            except RuntimeError as exc:
                plate, error = None, str(exc)
            result = {"plate": plate, "error": error,
                      "elapsed_ms": round((time.monotonic() - start) * 1000)}
            scan_results[lane] = result
            return jsonify(result)
        finally:
            scans[lane].release()

    def body():
        data = request.get_json(silent=True)
        if not isinstance(data, dict):
            raise ValueError("Dữ liệu yêu cầu không hợp lệ.")
        return data

    def field(data, key):
        value = data.get(key)
        if not isinstance(value, str):
            raise ValueError("Thiếu thông tin bắt buộc.")
        return value.strip()

    @app.errorhandler(ValueError)
    def bad_request(error):
        return jsonify(error=str(error)), 400

    @app.post("/api/admin/vehicles")
    def register():
        data = body()
        return jsonify(plate=parking.register(field(data, "plate"), field(data, "owner")))

    @app.post("/api/admin/payment")
    def confirm_payment():
        data = body()
        parking.confirm_payment(field(data, "visit"), field(data, "plate"))
        return jsonify(ok=True)

    @app.post("/api/admin/demo")
    def demo():
        if not parking.demo:
            abort(404)
        data = body()
        lane, action = data.get("lane"), data.get("action")
        if type(lane) is not int or lane not in (0, 1):
            raise ValueError("Cổng không hợp lệ.")
        if action == "arrive":
            plate = field(data, "plate")
            if not normalize_plate(plate):
                raise ValueError("Biển số chưa đúng định dạng.")
            parking.demo_arrival(lane, plate)
        elif action in ("pass", "cancel"):
            parking.demo_finish(lane, action == "pass")
        else:
            raise ValueError("Thao tác không hợp lệ.")
        return jsonify(ok=True)

    return app


def camera_config(config, config_dir=None):
    cameras = config.get("cameras")
    executable = config.get("tesseract", "tesseract")
    if not isinstance(executable, str):
        raise ValueError("Cấu hình đường dẫn Tesseract phải là chuỗi.")
    executable = shutil.which(executable)
    if not executable:
        raise ValueError("Không tìm thấy Tesseract. Kiểm tra PATH hoặc trường tesseract.")
    if not isinstance(cameras, list) or len(cameras) != 2 or any(not isinstance(cam, dict) for cam in cameras):
        raise ValueError("Cần cấu hình camera cổng vào và camera thứ hai.")
    result = []
    for slot, camera in enumerate(cameras):
        source = camera.get("source")
        role = camera.get("role", ("entry", "exit")[slot])
        if role not in (("entry",) if slot == 0 else ("exit", "overview")):
            raise ValueError("Camera đầu phải là entry, camera thứ hai là exit hoặc overview.")
        roi = camera.get("roi", [0, 0, 1, 1] if role == "overview" else None)
        if not (type(source) is int and source >= 0 or isinstance(source, str) and
                source.startswith(("rtsp://", "rtsps://")) and urlsplit(source).hostname):
            raise ValueError("Nguồn camera phải là chỉ số USB hoặc URL RTSP.")
        if (not isinstance(roi, list) or len(roi) != 4
                or any(type(v) not in (float, int) or not 0 <= v <= 1 for v in roi)
                or roi[2] <= 0 or roi[3] <= 0
                or roi[0] + roi[2] > 1 or roi[1] + roi[3] > 1):
            raise ValueError("ROI phải là [x, y, rộng, cao] theo tỷ lệ khung hình.")
        resolution = camera.get("resolution", [1920, 1080] if role == "entry" and type(source) is int else None)
        if resolution is not None and (type(source) is not int or not isinstance(resolution, list)
                                      or len(resolution) != 2
                                      or any(type(value) is not int or not 1 <= value <= 8192 for value in resolution)):
            raise ValueError("resolution của camera USB phải là [rộng, cao], hoặc null.")
        fps = camera.get("capture_fps", 30)
        if type(fps) is not int or not 1 <= fps <= 120:
            raise ValueError("capture_fps phải nằm trong khoảng 1 đến 120.")
        zoom = camera.get("zoom", 1)
        if type(zoom) not in (int, float) or not 1 <= zoom <= 2:
            raise ValueError("zoom của camera phải nằm trong khoảng 1 đến 2.")
        reader = OCRCamera(source, roi, executable, role, resolution, fps, zoom)
        automatic = camera.get("automatic", False)
        if type(automatic) is not bool or (automatic and role == "overview"):
            raise ValueError("Chỉ bật automatic trên camera đọc biển.")
        zones = camera.get("slot_zones")
        if zones is not None:
            if (role != "overview" or not isinstance(zones, list) or len(zones) != CAPACITY
                    or any(not isinstance(zone, list) or len(zone) != 4
                           or any(not isinstance(point, list) or len(point) != 2
                                  or any(type(v) not in (float, int) or not 0 <= v <= 1 for v in point)
                                  for point in zone)
                           for zone in zones)):
                raise ValueError("slot_zones cần bốn ô trên camera toàn cảnh, mỗi ô có bốn điểm [x, y].")
            import cv2
            import numpy as np

            if any(not cv2.isContourConvex(np.asarray(zone, dtype=np.float32)) for zone in zones):
                raise ValueError("Mỗi ô trong slot_zones phải là tứ giác lồi, các điểm đi quanh viền ô.")
        model = camera.get("detection_model")
        if model is not None:
            if not ((role == "entry" and automatic) or zones) or not isinstance(model, str) or not model.strip():
                raise ValueError("detection_model dùng với camera cổng vào bật automatic hoặc camera toàn cảnh có ô đỗ.")
            model = (config_dir or Path.cwd()) / model
            if model.suffix.lower() != ".pt" or not model.is_file():
                raise ValueError("detection_model cần trỏ tới tệp trọng số .pt có sẵn.")
        models = Path(__file__).resolve().parents[2] / "data" / "models"
        device = camera.get("inference_device", "cpu")
        if automatic:
            if any(not (models / name).is_file() for name in ("yolo11n.pt", "plate-yolov9t.onnx")):
                raise ValueError("Cần đặt yolo11n.pt và plate-yolov9t.onnx trong data/models.")
            if device not in ("cpu", "cuda:0") or (device == "cuda:0" and not model):
                raise ValueError("inference_device dùng cpu hoặc cuda:0 với model cổng vào.")
            reader.automatic = AutomaticReader(reader, models, model,
                                               PlateTextReader(device) if model else None, device)
        if zones is not None:
            from .overview import OverviewReader

            model = model or models / "yolo11n.pt"
            if not model.is_file() or device not in ("cpu", "cuda:0"):
                raise ValueError("Camera toàn cảnh cần tệp model .pt và inference_device cpu hoặc cuda:0.")
            reader.overview = OverviewReader(reader, zones, model, device)
        result.append(reader)
    if result[0].source == result[1].source:
        raise ValueError("Hãy cấu hình hai nguồn camera khác nhau.")
    return result


def main():
    parser = argparse.ArgumentParser(description="Vận hành SmartPKC")
    parser.add_argument("--config", type=Path, default=Path("config.json"))
    parser.add_argument("--host", help="Địa chỉ lắng nghe, mặc định 127.0.0.1")
    parser.add_argument("--port", type=int, help="Cổng HTTP, mặc định 8000")
    parser.add_argument("--cert", help="Chứng chỉ HTTPS được trình duyệt tin cậy")
    parser.add_argument("--key", help="Khóa riêng HTTPS tương ứng")
    args = parser.parse_args()
    try:
        config = (json.loads(args.config.read_text(encoding="utf-8-sig"))
                  if args.config.exists() or args.config != Path("config.json") else {})
        if not isinstance(config, dict) or config.get("mode", "demo") not in ("demo", "live"):
            raise ValueError("mode phải là demo hoặc live.")
        host = args.host or config.get("host", "127.0.0.1")
        port = args.port if args.port is not None else config.get("port", 8000)
        ipaddress.ip_address(host)
        if type(port) is not int or not 1 <= port <= 65535:
            raise ValueError("Cổng HTTP phải nằm trong khoảng 1 đến 65535.")
        if bool(args.cert) != bool(args.key):
            raise ValueError("Cần truyền cả --cert và --key để bật HTTPS.")
        demo = config.get("mode", "demo") == "demo"
        cameras = [] if demo else camera_config(config, args.config.resolve().parent)
        serial_port = config.get("serial_port")
        if serial_port is not None and (not isinstance(serial_port, str) or not serial_port.strip()):
            raise ValueError("serial_port phải là tên cổng COM hoặc null để xem camera riêng.")
        if not demo and serial_port and not cameras[0].automatic:
            raise ValueError("Cổng vào cần camera entry với automatic: true để xác nhận cả xe và biển số.")
    except (OSError, ValueError, TypeError) as error:
        parser.error(str(error))
    root = Path(__file__).resolve().parents[2]
    data = root / "data"
    data.mkdir(exist_ok=True)
    dataset = None
    dataset_dir = config.get("dataset_dir")
    if dataset_dir is not None:
        if not isinstance(dataset_dir, str) or not dataset_dir.strip():
            parser.error("dataset_dir phải là đường dẫn thư mục ảnh.")
        directory = args.config.resolve().parent / dataset_dir
        if directory.is_dir():
            dataset = Dataset(directory, data / "dataset-review.json")
    parking = Parking(data / ("demo.db" if demo else "parking.db"), cameras, demo=demo)
    bridge = SerialBridge(serial_port, parking) if not demo and serial_port else None
    for camera in cameras:
        camera.reader.start()
        if camera.automatic:
            camera.automatic.thread.start()
        if camera.overview:
            camera.overview.thread.start()
    if bridge:
        parking.sender = bridge.send
        bridge.thread.start()
    device = cameras[0].automatic.device if cameras and cameras[0].automatic else "cpu"
    app = create_app(parking, dataset, AutoLabeler(data / "models", device) if dataset else None)
    try:
        app.run(host=host, port=port, use_reloader=False,
                ssl_context=(args.cert, args.key) if args.cert else None)
    finally:
        if bridge:
            bridge.stop.set()
            bridge.thread.join(2)
        for camera in cameras:
            camera.stopped.set()
            with camera.frames:
                camera.frames.notify_all()
            if camera.automatic:
                with camera.automatic.updated:
                    camera.automatic.updated.notify_all()
        for worker in parking.workers:
            worker.shutdown(cancel_futures=True)
        for camera in cameras:
            camera.reader.join(2)
            if camera.preview_worker.ident is not None:
                camera.preview_worker.join(2)
            if camera.automatic:
                camera.automatic.thread.join(2)
            if camera.overview:
                camera.overview.thread.join(2)
        parking.db.close()


if __name__ == "__main__":
    main()
