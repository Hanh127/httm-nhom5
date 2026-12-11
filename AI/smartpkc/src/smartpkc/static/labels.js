import {requestJSON, setText} from "./shared.js";

const byId = (id) => document.getElementById(id);
const filter = byId("filter");
const classFilter = byId("class-filter");
const image = byId("image");
const picture = byId("picture");
const overlay = byId("overlay");
const feedback = byId("feedback");
const originalToggle = byId("show-original");
const classInput = byId("class");
const reviewButtons = [...document.querySelectorAll("[data-review]")];
const colors = ["#83d4fa", "#ffcf89", "#a8ef96", "#f0a9dd"];
const states = {pending: "Chưa rà", correct: "Đã xác nhận đúng", fix: "Cần sửa"};
const drafts = new Map();
const proposals = new Map();
let images = [];
let classes = [];
let visible = [];
let index = 0;
let busy = false;
let original = null;
let drawTarget = null;
let gesture = null;

const current = () => visible[index];
const endpoint = (item) => "/api/admin/dataset/" + item.id;
const editableBoxes = (item) => drafts.get(item.id) ?? item.boxes;

function list(node, items) {
  node.replaceChildren(...items);
  node.hidden = !items.length;
}

function line(text) {
  const item = document.createElement("li");
  item.textContent = text;
  return item;
}

function action(label, callback) {
  const button = document.createElement("button");
  button.className = "quiet-button";
  button.type = "button";
  button.disabled = busy;
  button.textContent = label;
  button.addEventListener("click", callback);
  return button;
}

function positionBox(rectangle, box) {
  rectangle.style.left = (100 * box.left) + "%";
  rectangle.style.top = (100 * box.top) + "%";
  rectangle.style.width = (100 * (box.right - box.left)) + "%";
  rectangle.style.height = (100 * (box.bottom - box.top)) + "%";
}

function rectangle(box, title, proposed = false) {
  const node = document.createElement("div");
  node.className = "label-box";
  node.toggleAttribute("data-suggestion", proposed);
  positionBox(node, box);
  node.style.setProperty("--box-color", colors[box.class % colors.length]);
  if (title) {
    const label = document.createElement("span");
    label.textContent = title;
    node.append(label);
  }
  return node;
}

function renderOverlay(item, boxes) {
  const saved = boxes.map((box, i) => rectangle(box, (i + 1) + ". " + box.name));
  const suggested = original ? [] : (proposals.get(item.id) ?? []).map(
    (box) => rectangle(box, "Gợi ý · " + box.name, true));
  overlay.replaceChildren(...saved, ...suggested);
}

function renderObjects(item, boxes) {
  const listItems = boxes.map((box, i) => {
    const row = line((i + 1) + ". " + box.name);
    if (!original) {
      row.append(action("Vẽ lại", () => {
        classInput.value = box.class;
        startDrawing(i);
      }), action("Bỏ", () => {
        drafts.set(item.id, editableBoxes(item).filter((_, position) => position !== i));
        stopDrawing();
        render();
      }));
    }
    return row;
  });
  list(byId("objects"), listItems.length ? listItems : [line("Ảnh chưa có khung nhãn")]);
}

function overlap(a, b) {
  const w = Math.max(0, Math.min(a.right, b.right) - Math.max(a.left, b.left));
  const h = Math.max(0, Math.min(a.bottom, b.bottom) - Math.max(a.top, b.top));
  const area = (box) => (box.right - box.left) * (box.bottom - box.top);
  return w * h / (area(a) + area(b) - w * h);
}

function addProposal(item, proposal) {
  const boxes = [...editableBoxes(item)];
  const match = boxes.findIndex((box) => box.class === proposal.class && overlap(box, proposal) >= 0.35);
  if (match >= 0) boxes[match] = proposal;
  else boxes.push(proposal);
  drafts.set(item.id, boxes);
  proposals.set(item.id, proposals.get(item.id).filter((box) => box !== proposal));
  render();
}

function render() {
  const tally = {pending: 0, correct: 0, fix: 0};
  const counts = new Map();
  let unlabeled = 0;
  for (const item of images) {
    tally[item.review]++;
    if (!item.boxes.length) unlabeled++;
    for (const id of new Set(item.boxes.map((box) => box.class))) {
      counts.set(id, (counts.get(id) ?? 0) + 1);
    }
  }
  classFilter.options[1].textContent = "Không có khung nhãn (" + unlabeled + ")";
  for (const [labelIndex, label] of classes.entries()) {
    classFilter.options[labelIndex + 2].textContent = label.name + " (" + (counts.get(label.id) ?? 0) + ")";
  }
  setText(byId("summary"), images.length + " ảnh · " + tally.pending + " chưa rà · " +
    tally.correct + " đúng · " + tally.fix + " cần sửa");
  filter.disabled = busy;
  classFilter.disabled = busy;
  const item = current();
  byId("review").hidden = !item;
  byId("empty").hidden = !!item;
  if (!item) {
    setText(byId("empty"), "Không có ảnh trong bộ lọc này.");
    return;
  }
  const src = endpoint(item) + "/image";
  if (image.getAttribute("src") !== src) {
    overlay.hidden = true;
    image.src = src;
  }
  const boxes = original ? original.boxes : editableBoxes(item);
  setText(byId("file-name"), item.name);
  setText(byId("position"), (index + 1) + " / " + visible.length);
  setText(byId("review-state"), states[item.review] + (item.corrected ? " · đã có bản sửa" : ""));
  byId("previous").disabled = busy || index === 0;
  byId("next").disabled = busy || index === visible.length - 1;
  originalToggle.disabled = busy;
  originalToggle.checked = !!original;
  byId("compare").hidden = !item.corrected;
  byId("editor").hidden = !!original;
  byId("draw-box").disabled = busy || !classInput.options.length;
  byId("auto-label").disabled = busy;
  byId("save-labels").disabled = busy;
  byId("discard-labels").disabled = busy;
  byId("draft-actions").hidden = !drafts.has(item.id);
  for (const button of reviewButtons) button.disabled = busy || !!original || drafts.has(item.id);
  renderObjects(item, boxes);
  list(byId("issues"), (original?.issues ?? item.issues).map(line));
  list(byId("suggestions"), (proposals.get(item.id) ?? []).map((box) => {
    const score = Math.round(box.confidence * 100);
    const row = line(box.name + " · " + score + "%");
    row.append(action("Dùng", () => addProposal(item, box)));
    return row;
  }));
  renderOverlay(item, boxes);
}

function resetView() {
  original = null;
  stopDrawing();
  setText(feedback, "");
}

function applyFilter() {
  visible = images.filter((item) => {
    const matchesStatus = filter.value === "all" ||
      (filter.value === "issues" ? item.issues.length :
        filter.value === "edited" ? item.corrected : item.review === filter.value);
    const matchesClass = classFilter.value === "all" ||
      (classFilter.value === "none" ? !item.boxes.length :
        item.boxes.some((box) => box.class === Number(classFilter.value)));
    return matchesStatus && matchesClass;
  });
  index = Math.max(0, Math.min(index, visible.length - 1));
  render();
}

function move(delta) {
  const next = index + delta;
  if (busy || next < 0 || next >= visible.length) return;
  index = next;
  resetView();
  render();
}

function alignOverlay() {
  overlay.style.width = image.clientWidth + "px";
  overlay.style.height = image.clientHeight + "px";
  overlay.hidden = !image.complete || !image.naturalWidth || !byId("show-labels").checked;
}

function startDrawing(target) {
  if (!image.complete || !image.naturalWidth || !classInput.options.length) return;
  drawTarget = target;
  picture.dataset.drawing = "true";
  byId("show-labels").checked = true;
  byId("draw-hint").hidden = false;
  alignOverlay();
}

function stopDrawing() {
  drawTarget = null;
  gesture?.node.remove();
  gesture = null;
  delete picture.dataset.drawing;
  byId("draw-hint").hidden = true;
}

function location(event) {
  const bounds = image.getBoundingClientRect();
  const clamp = (value) => Math.max(0, Math.min(1, value));
  return [clamp((event.clientX - bounds.left) / bounds.width),
    clamp((event.clientY - bounds.top) / bounds.height)];
}

function moveRectangle(event) {
  const [x, y] = location(event);
  const {start, box, node} = gesture;
  box.left = Math.min(x, start[0]);
  box.right = Math.max(x, start[0]);
  box.top = Math.min(y, start[1]);
  box.bottom = Math.max(y, start[1]);
  positionBox(node, box);
}

picture.addEventListener("pointerdown", (event) => {
  if (busy || drawTarget === null || event.button !== 0) return;
  event.preventDefault();
  picture.setPointerCapture(event.pointerId);
  const start = location(event);
  const box = {class: Number(classInput.value), name: classInput.selectedOptions[0].textContent,
    left: start[0], right: start[0], top: start[1], bottom: start[1]};
  const node = rectangle(box, "");
  node.classList.add("label-draft");
  overlay.append(node);
  gesture = {start, box, node};
});
picture.addEventListener("pointermove", (event) => { if (gesture) moveRectangle(event); });
picture.addEventListener("pointercancel", stopDrawing);
picture.addEventListener("pointerup", (event) => {
  if (!gesture) return;
  moveRectangle(event);
  const {box} = gesture;
  const item = current();
  if (box.right - box.left >= 0.003 && box.bottom - box.top >= 0.003) {
    const boxes = [...editableBoxes(item)];
    if (drawTarget === -1) boxes.push(box);
    else boxes[drawTarget] = box;
    drafts.set(item.id, boxes);
  }
  stopDrawing();
  render();
});

async function work(callback) {
  if (busy || !current()) return;
  busy = true;
  stopDrawing();
  setText(feedback, "");
  feedback.dataset.error = "false";
  render();
  try {
    await callback(current());
  } catch (error) {
    feedback.dataset.error = "true";
    setText(feedback, error.message);
  } finally {
    busy = false;
    render();
  }
}

for (const control of [filter, classFilter]) {
  control.addEventListener("change", () => { index = 0; resetView(); applyFilter(); });
}
byId("previous").addEventListener("click", () => move(-1));
byId("next").addEventListener("click", () => move(1));
byId("draw-box").addEventListener("click", () => startDrawing(-1));
image.addEventListener("load", alignOverlay);
new ResizeObserver(alignOverlay).observe(image);
byId("show-labels").addEventListener("change", alignOverlay);
document.addEventListener("keydown", (event) => {
  if (event.key === "Escape") stopDrawing();
  if (event.target.closest("input, select, button") || event.altKey || event.ctrlKey || event.metaKey) return;
  if (event.key === "ArrowLeft") move(-1);
  if (event.key === "ArrowRight") move(1);
});

originalToggle.addEventListener("change", () => {
  if (!originalToggle.checked) {
    original = null;
    render();
    return;
  }
  work(async (item) => { original = await requestJSON(endpoint(item) + "/labels/original"); });
});
byId("auto-label").addEventListener("click", () => work(async (item) => {
  setText(feedback, "Đang tìm xe và biển số…");
  const result = await requestJSON(endpoint(item) + "/suggest", {}, 60000);
  proposals.set(item.id, result.boxes);
  setText(feedback, result.boxes.length ? "Nét đứt là khung gợi ý. Chọn Dùng ở khung phù hợp."
    : "Mô hình chưa tìm được khung đủ tin cậy. Có thể vẽ khung trên ảnh.");
}));
byId("save-labels").addEventListener("click", () => work(async (item) => {
  const saved = await requestJSON(endpoint(item) + "/labels", {boxes: drafts.get(item.id)});
  Object.assign(item, saved);
  drafts.delete(item.id);
  applyFilter();
  setText(feedback, "Đã lưu bản sửa nhãn.");
}));
byId("discard-labels").addEventListener("click", () => {
  drafts.delete(current().id);
  stopDrawing();
  render();
});

for (const button of reviewButtons) {
  button.addEventListener("click", () => work(async (item) => {
    await requestJSON(endpoint(item) + "/review", {status: button.dataset.review});
    item.review = button.dataset.review;
    setText(feedback, "Đã lưu kết quả rà soát.");
    applyFilter();
  }));
}

try {
  const dataset = await requestJSON("/api/admin/dataset");
  images = dataset.images;
  classes = dataset.classes;
  for (const label of classes) {
    classInput.add(new Option(label.name, label.id));
    classFilter.add(new Option(label.name, label.id));
  }
  const initialFilter = new URLSearchParams(window.location.search).get("filter");
  if ([...filter.options].some((option) => option.value === initialFilter)) filter.value = initialFilter;
  applyFilter();
  if (!dataset.configured) setText(byId("empty"), "Chưa cấu hình thư mục ảnh để rà nhãn.");
} catch (error) {
  byId("empty").hidden = false;
  setText(byId("summary"), "Chưa tải được danh sách ảnh");
  setText(byId("empty"), error.message);
}

