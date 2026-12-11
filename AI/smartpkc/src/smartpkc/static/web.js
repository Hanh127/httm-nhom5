import {cameraPreview, overviewText, poll, recognitionText, renderAvailability, requestJSON, setText} from "./shared.js";

const names = ["Cổng vào", "Cổng ra"];
const selector = (query) => document.querySelector(query);
const gates = selector("#gates");
gates.innerHTML = names.map((name, lane) => `
  <article class="gate">
    <div class="gate-heading"><h3>${name}</h3><span class="gate-status">—</span></div>
    <figure class="camera" hidden>
      <img alt="Góc nhìn camera ${name.toLowerCase()}" hidden>
      <figcaption>Đang chờ camera</figcaption>
    </figure>
    <p class="gate-message"></p>
    ${lane === 1 ? `
    <form class="stack payment" hidden>
      <label>Biển số của phiên gửi<input name="plate" list="active-plates" required maxlength="20"></label>
      <datalist id="active-plates"></datalist>
      <button>Xác nhận thanh toán mô phỏng</button>
    </form>` : ""}
    <form class="stack simulator" hidden>
      <label>Biển số mô phỏng<input name="plate" required maxlength="20" value="59-X3 123.45"></label>
      <div class="actions">
        <button>Xe đến</button>
        <button class="quiet-button" type="button" data-command="pass">Xe đã qua</button>
        <button class="quiet-button" type="button" data-command="cancel">Xe rời làn</button>
      </div>
    </form>
    <p class="feedback" aria-live="polite"></p>
  </article>`).join("");

async function action(container, button, endpoint, payload, success) {
  const feedback = container.querySelector(".feedback");
  button.dataset.pending = "true";
  button.disabled = true;
  try {
    await requestJSON(endpoint, payload);
    feedback.dataset.error = "false";
    setText(feedback, success);
    return true;
  } catch (error) {
    feedback.dataset.error = "true";
    setText(feedback, error.message);
    return false;
  } finally {
    delete button.dataset.pending;
    button.disabled = button.dataset.blocked === "true";
  }
}

function toggle(button, disabled) {
  button.dataset.blocked = disabled;
  button.disabled = disabled || button.dataset.pending === "true";
}

[...gates.children].forEach((card, lane) => {
  const payment = card.querySelector(".payment");
  const simulator = card.querySelector(".simulator");
  payment?.addEventListener("submit", (event) => {
    event.preventDefault();
    action(card, event.submitter, "/api/admin/payment",
      {visit: card.dataset.visit, plate: payment.elements.plate.value}, "Đã xác nhận thanh toán mô phỏng.");
  });
  simulator.addEventListener("submit", (event) => {
    event.preventDefault();
    action(card, event.submitter, "/api/admin/demo",
      {lane, action: "arrive", plate: simulator.elements.plate.value}, "Đã mô phỏng xe đến.");
  });
  for (const button of simulator.querySelectorAll("[data-command]")) {
    button.addEventListener("click", () => action(card, button, "/api/admin/demo",
      {lane, action: button.dataset.command},
      button.dataset.command === "pass" ? "Đã mô phỏng xe qua." : "Đã mô phỏng xe rời làn."));
  }
});

const registration = selector("#register");
registration.addEventListener("submit", async (event) => {
  event.preventDefault();
  const saved = await action(registration, event.submitter, "/api/admin/vehicles",
    Object.fromEntries(new FormData(registration)), "Đã lưu đăng ký.");
  if (saved) registration.reset();
});

const dateTime = new Intl.DateTimeFormat("vi-VN", {
  timeZone: "Asia/Ho_Chi_Minh", dateStyle: "short", timeStyle: "medium",
});
const time = (value) => value ? dateTime.format(new Date(value)) : "Đang gửi";

function table(selectorText, rows, empty, columns) {
  const target = selector(selectorText);
  const signature = JSON.stringify(rows);
  if (signature === target.dataset.rows) return;
  target.dataset.rows = signature;
  if (!rows.length) {
    target.replaceChildren(document.createElement("tr"));
    const placeholder = target.firstElementChild.insertCell();
    placeholder.colSpan = columns;
    placeholder.textContent = empty;
    return;
  }
  const fragment = document.createDocumentFragment();
  for (const row of rows) {
    const tr = document.createElement("tr");
    for (const value of row) tr.insertCell().textContent = value;
    fragment.append(tr);
  }
  target.replaceChildren(fragment);
}

function renderGates(state) {
  [...gates.children].forEach((card, lane) => {
    const gate = state?.gates[lane];
    const current = gate?.current;
    const title = !state?.online ? "ESP32 ngoại tuyến" : !gate.ln ? "Chưa hiệu chỉnh"
      : gate.man ? "Thủ công" : gate.mv ? "Đang chuyển động" : gate.open ? "Đang mở" : "Đóng";
    setText(card.querySelector(".gate-status"), title);
    setText(card.querySelector(".gate-message"), current
      ? [current.plate, current.note].filter(Boolean).join(" · ")
      : gate?.det ? "Có xe tại làn" : "Chưa có lượt chờ");
    const payment = card.querySelector(".payment");
    const awaitingPayment = current?.state === "payment";
    if (payment) {
      payment.hidden = !awaitingPayment;
      if (awaitingPayment && !payment.elements.plate.value && current.plate) {
        payment.elements.plate.value = current.plate;
      }
      const list = payment.querySelector("datalist");
      const plates = state?.sessions.filter((row) => !row.departed).map((row) => row.plate) ?? [];
      const signature = JSON.stringify(plates);
      if (list.dataset.plates !== signature) {
        list.dataset.plates = signature;
        list.replaceChildren(...plates.map((plate) => new Option(plate, plate)));
      }
    }
    const visit = current?.id ?? "";
    if (card.dataset.visit !== visit) {
      card.dataset.visit = visit;
      if (payment) payment.elements.plate.value = current?.plate ?? "";
      setText(card.querySelector(".feedback"), "");
    }
    const simulator = card.querySelector(".simulator");
    simulator.hidden = !state?.demo;
    toggle(simulator.querySelector('button:not([type])'), !!current);
    toggle(simulator.querySelector('[data-command="pass"]'), current?.state !== "authorized");
    toggle(simulator.querySelector('[data-command="cancel"]'), !current);
  });
}

let cameraState = null;

function renderCameras() {
  [...gates.children].forEach((card, lane) => {
    const camera = card.querySelector(".camera");
    const role = cameraState?.camera_roles[lane];
    const visible = !!role && !cameraState.demo;
    const online = visible && cameraState.camera_online?.[lane];
    camera.hidden = !visible;
    const image = camera.querySelector("img");
    const name = role === "overview" ? "Camera toàn cảnh" : `Camera ${names[lane].toLowerCase()}`;
    image.alt = name;
    cameraPreview(image, lane, online);
    const recognition = cameraState?.recognition?.[lane];
    const result = role === "overview" ? overviewText(cameraState?.overview)
      : recognition ? recognitionText(recognition) : "";
    setText(camera.querySelector("figcaption"),
      [name, online ? "Trực tuyến" : "Chưa có ảnh", online ? result : ""].filter(Boolean).join(" · "));
  });
}
document.addEventListener("visibilitychange", renderCameras);
for (const image of gates.querySelectorAll(".camera img")) {
  image.addEventListener("error", () => {
    image.removeAttribute("src");
    image.hidden = true;
    setText(image.parentElement.querySelector("figcaption"), "Đang nối lại luồng camera…");
  });
}

poll("/api/admin/status", (state) => {
  cameraState = state;
  renderAvailability(state);
  renderGates(state);
  renderCameras();
  setText(selector("#active"), `${state?.active ?? "—"} phiên gửi đang mở`);
  if (!state) return;
  table("#sessions", state.sessions.map((row) => [row.plate, time(row.entered), time(row.departed)]),
    "Chưa có phiên gửi xe.", 3);
  table("#visits", state.visits.map((row) => [time(row.created), names[row.lane], row.plate ?? "—", row.note]),
    "Chưa có lượt xe tại cổng.", 4);
  setText(selector("#registered"), `Xe đã đăng ký (${state.vehicles.length})`);
  const list = selector("#vehicles");
  const items = state.vehicles.map((row) => `${row.plate} · ${row.owner}`);
  if (list.dataset.items !== JSON.stringify(items)) {
    list.dataset.items = JSON.stringify(items);
    list.replaceChildren(...items.map((text) => {
      const item = document.createElement("li");
      item.textContent = text;
      return item;
    }));
  }
}, 600);
