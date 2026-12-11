import {cameraPreview, overviewText, poll, recognitionText, setText} from "./shared.js";

const cards = [...document.querySelectorAll(".camera-card")];
const laneNames = ["Vào", "Ra"];
const missing = "—";

function updateTable(id, rows) {
  const body = document.getElementById(id);
  const signature = JSON.stringify(rows);
  if (body.dataset.rows === signature) return;
  body.dataset.rows = signature;
  const content = document.createDocumentFragment();
  for (const row of rows) {
    const line = document.createElement("tr");
    for (const value of row) line.insertCell().textContent = value;
    content.append(line);
  }
  body.replaceChildren(content);
}

function renderESP(esp) {
  const serial = document.getElementById("serial");
  serial.dataset.online = !!esp?.online;
  setText(serial, esp?.online
    ? `ESP32 trực tuyến · bản tin ${esp.age_ms} ms trước`
    : "Chưa nhận dữ liệu Serial từ ESP32");
  setText(document.getElementById("slot-summary"), esp?.online
    ? `${esp.free}/4 ô trống · ESP32 chạy ${esp.uptime ?? missing} giây`
    : "Các chỉ số sẽ hiện khi ESP32 gửi dữ liệu");
  updateTable("slot-readings", Array.from({length: 4}, (_, i) => {
    const slot = esp?.slots?.[i];
    const distance = slot?.d >= 0 ? `${slot.d.toFixed(1)} cm` : missing;
    const state = !slot ? missing : slot.f === "ERROR" || ["OFF", "NOSRC"].includes(slot.w)
      ? "Cần kiểm tra" : slot.o == null ? "Chưa rõ" : slot.o ? "Có xe" : "Trống";
    return [i + 1, distance, state, slot?.e ?? missing];
  }));
  updateTable("gate-readings", laneNames.map((lane, i) => {
    const gate = esp?.gates?.[i];
    const ir = !gate ? missing : !gate.en ? "Tắt" : gate.det ? "Có xe" : "Không có xe";
    const servo = !gate ? missing : !gate.ln ? "Chưa hiệu chỉnh" : gate.mv
      ? "Đang di chuyển" : gate.open ? "Mở" : "Đóng";
    const auth = !gate?.visit ? missing : gate.auth ? "Đã xác nhận"
      : gate.phase === "WAIT_CAMERA" ? "Chờ camera"
        : gate.phase === "WAIT_PAYMENT" ? "Chờ thanh toán" : "Đang chờ";
    return [lane, ir, servo, auth];
  }));
}

function renderTest(card, result) {
  const output = card.querySelector("output");
  output.dataset.found = !!result?.plate;
  const text = result
    ? `${result.plate || result.error || "Chưa xác nhận được biển"} · ${result.elapsed_ms} ms`
    : "Chưa thử OCR";
  setText(output, text);
}

function renderAutomatic(card, result, online) {
  const output = card.querySelector("output");
  output.dataset.found = !!result.verified;
  const state = online || result.error ? recognitionText(result) : "Đang chờ camera";
  setText(output, `Tự động · ${state}`);
}

function renderPreview(card) {
  const image = card.querySelector("img");
  cameraPreview(image, card.dataset.lane, card.dataset.online === "true");
  card.querySelector("figcaption").hidden = !image.hidden;
}
document.addEventListener("visibilitychange", () => cards.forEach(renderPreview));
cards.forEach((card) => {
  const image = card.querySelector("img");
  image.addEventListener("error", () => {
    image.removeAttribute("src");
    image.hidden = true;
    card.querySelector("figcaption").hidden = false;
  });
});

cards.forEach((card) => {
  const button = card.querySelector("button");
  button.addEventListener("click", async () => {
    card.dataset.scanning = "true";
    button.disabled = true;
    const output = card.querySelector("output");
    output.dataset.found = false;
    setText(output, "Đang đọc biển trong khung xanh…");
    try {
      const resp = await fetch(`/api/admin/cameras/${card.dataset.lane}/ocr`, {
        method: "POST", headers: {"Content-Type": "application/json"}, body: "{}",
        signal: AbortSignal.timeout(11000),
      });
      const result = await resp.json();
      if (!resp.ok) throw new Error(result.error);
      renderTest(card, result);
    } catch (error) {
      setText(output, error.message || "Yêu cầu OCR không thành công");
    } finally {
      delete card.dataset.scanning;
      button.disabled = card.dataset.online !== "true";
    }
  });
});

poll("/api/admin/diagnostics", (state) => {
  const service = document.getElementById("service");
  service.dataset.online = !!state;
  setText(service, !state ? "Mất kết nối máy chủ" : state.demo ? "Chế độ mô phỏng" : "Dịch vụ đang chạy");
  renderESP(state?.esp);
  cards.forEach((card, i) => {
    const cam = state?.cameras[i];
    const overview = cam?.role === "overview" || (!cam && i === 1);
    if (i === 1) {
      setText(card.querySelector("h3"), overview ? "Camera toàn cảnh bãi xe" : "Camera cổng ra");
      card.querySelector("img").alt = overview ? "Khung hình toàn cảnh bãi xe" : "Khung hình cổng ra";
    }
    card.querySelector(".ocr").hidden = overview;
    const button = card.querySelector("button");
    button.hidden = !!cam?.automatic;
    card.dataset.online = !!cam?.online;
    const source = cam?.usb_index != null ? `USB #${cam.usb_index}` : "Nguồn camera";
    const codec = cam?.pixel_format ? ` · ${cam.pixel_format === "MJPG" ? "MJPEG" : cam.pixel_format}` : "";
    const detection = cam?.automatic?.detection_ms;
    const inference = cam?.automatic?.detection_fps;
    const device = cam?.automatic?.device === "cuda:0" ? "CUDA" : "CPU";
    const timing = detection != null ? ` · ${device} ${detection} ms${inference != null ? ` · nhận diện ${inference} FPS` : ""}` : "";
    const parking = overviewText(cam?.overview);
    setText(card.querySelector(".metrics"), cam?.online
      ? `Trực tuyến · ${source} · ${cam.width} × ${cam.height} · ${cam.fps ?? missing} FPS${codec} · khung ${cam.age_ms} ms trước${timing}${parking ? " · " + parking : ""}`
      : `${source} · chưa có ảnh`);
    button.disabled = !cam?.online || card.dataset.scanning === "true";
    if (cam?.automatic) renderAutomatic(card, cam.automatic, cam.online);
    else if (card.dataset.scanning !== "true") renderTest(card, cam?.test);
    renderPreview(card);
  });
}, 600);
