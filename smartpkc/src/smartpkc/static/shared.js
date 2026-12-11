export function setText(node, text) {
  if (node.textContent !== String(text)) node.textContent = text;
}

export function recognitionText(result) {
  if (result.error) return result.error;
  if (result.pending) return "Đang chờ kết quả nhận diện";
  if (result.plate) return `Biển số ${result.plate}${result.verified ? "" : " · cần kiểm tra"}`;
  if (result.stage === "no_plate") return "Chưa khoanh được biển tại vạch dừng";
  if (result.stage === "unclear") return "Đã thấy biển · chưa đọc đủ rõ";
  if (result.stage === "reading") return "Đang đọc ký tự từ các ảnh rõ nhất";
  if (result.stage === "collecting") return "Đã khoanh biển · đang lấy ảnh rõ";
  if (result.stage === "locating" || result.vehicle_box) return "Đã phát hiện xe · đang tìm biển";
  return "Chờ xe tới vạch dừng";
}

export function overviewText(result) {
  if (!result) return "";
  if (result.error) return result.error;
  if (!result.occupied?.some((busy) => busy !== null)) return "Đang nhận diện ô đỗ";
  const occupied = result.occupied.flatMap((busy, index) => busy ? [index + 1] : []);
  if (occupied.length) return "Có xe ở ô " + occupied.join(", ");
  return result.occupied.includes(null) ? "Đang xác nhận các ô đỗ" : "Cả 4 ô trống";
}

function setMarkup(node, markup) {
  if (node.dataset.markup !== markup) {
    node.innerHTML = markup;
    node.dataset.markup = markup;
  }
}

export function renderAvailability(state) {
  const connection = document.querySelector("#connection");
  const fromCamera = state?.slot_source === "camera";
  connection.dataset.online = state?.online === true || fromCamera;
  setText(connection, !state ? "Mất kết nối máy chủ"
    : state.demo ? "Đang mô phỏng"
    : fromCamera ? "Ô đỗ cập nhật từ camera toàn cảnh"
    : state.online ? "Đã kết nối ESP32" : "Đang chờ ESP32");
  setText(document.querySelector("#free"), state?.free ?? "—");
  setMarkup(document.querySelector("#meter"), Array.from({length: 4}, (_, i) =>
    i < state?.free ? '<span class="available"></span>' : '<span></span>').join(""));
  setMarkup(document.querySelector("#slots"), Array.from({length: 4}, (_, i) => {
    const slot = state?.slots[i];
    let [kind, label] = ["unknown", "Chưa rõ"];
    if ((state?.online || fromCamera) && slot) {
      if (slot.f === "ERROR") [kind, label] = ["fault", "Cần kiểm tra"];
      else if (slot.o === 1 || slot.o === true) [kind, label] = ["busy", "Có xe"];
      else if (slot.o === 0 || slot.o === false) [kind, label] = ["free", "Trống"];
    }
    return `<div class="slot" data-kind="${kind}"><strong>Ô ${i + 1}</strong><span>${label}</span></div>`;
  }).join(""));
}

export async function requestJSON(path, payload, timeout = 4500) {
  const options = {cache: "no-store", signal: AbortSignal.timeout(timeout)};
  if (payload !== undefined) {
    options.method = "POST";
    options.headers = {"Content-Type": "application/json"};
    options.body = JSON.stringify(payload);
  }
  const response = await fetch(path, options);
  if (!response.ok) {
    const data = await response.json().catch(() => ({}));
    throw new Error(data.error || "Yêu cầu chưa được xử lý. Vui lòng thử lại.");
  }
  return response.json();
}

export function poll(path, render, interval = 1200) {
  async function refresh() {
    let state;
    try {
      state = await requestJSON(path);
    } catch {
      state = null;
    }
    try {
      render(state);
    } finally {
      setTimeout(refresh, interval);
    }
  }
  refresh();
}

export function cameraPreview(image, lane, online) {
  if (!online || document.hidden) {
    image.removeAttribute("src");
    image.hidden = true;
    return;
  }
  if (!image.hasAttribute("src")) image.src = "/api/admin/cameras/" + lane + "/stream";
  image.hidden = false;
}
