#pragma once

const char CALIBRATION_PAGE[] PROGMEM = R"html(
<!doctype html>
<html lang="vi">
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Hiệu chỉnh cổng ESP32-S3</title>
<style>
  body { max-width: 36rem; margin: 2rem auto; padding: 0 1rem; font: 1rem system-ui, sans-serif; }
  form { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 1rem; }
  label { display: grid; gap: .25rem; }
  select, input, button { font: inherit; padding: .4rem; }
  input { min-width: 0; }
  .actions { display: flex; flex-wrap: wrap; gap: .5rem; margin-top: 1rem; }
  #feedback { min-height: 1.5rem; }
</style>
<h1>Hiệu chỉnh cổng</h1>
<label>Cổng cần chỉnh
  <select id="lane"><option value="0">Cổng vào</option><option value="1">Cổng ra</option></select>
</label>
<p id="status" role="status"></p>
<p>Dọn trống vùng cảm biến trước khi thử servo. Với servo 360°, đặt thanh chắn tại góc đóng trước khi lưu số đo.</p>
<form id="config">
  <label>Loại servo<select name="mode"><option>180</option><option>360</option></select></label>
  <label>Tín hiệu E18<select name="inv"><option value="0">Có xe ở mức thấp</option><option value="1">Có xe ở mức cao</option></select></label>
  <label>Góc mở (°)<input name="oa" type="number" step="0.1" required></label>
  <label>Góc đóng (°)<input name="ca" type="number" step="0.1" required></label>
  <label>Quay phải 90° (ms)<input name="m90R" type="number" min="0" max="20000"></label>
  <label>Quay trái 90° (ms)<input name="m90L" type="number" min="0" max="20000"></label>
  <label>Độ lệch xung servo 360° (µs)<input name="speed" type="number" min="100" max="600" required></label>
  <button>Lưu hiệu chỉnh</button>
</form>
<div class="actions">
  <button type="button" data-action="test_open">Thử góc mở</button>
  <button type="button" data-action="test_close">Thử góc đóng</button>
  <button type="button" data-action="auto">Về tự động</button>
</div>
<p id="feedback" aria-live="polite"></p>
<script>
const lane = document.querySelector('#lane');
const form = document.querySelector('#config');
const statusText = document.querySelector('#status');
const feedback = document.querySelector('#feedback');
const buttons = [...document.querySelectorAll('button')];
let selected = null;
let busy = false;
const phases = {IDLE: 'Đóng', WAIT_CAMERA: 'Chờ camera', WAIT_PAYMENT: 'Chờ thanh toán',
  OPENING: 'Đang mở', WAIT_PASS: 'Chờ xe qua', HOLD_OPEN: 'Đang giữ mở',
  CLOSING: 'Đang đóng', MAINTENANCE: 'Hiệu chỉnh'};

async function refresh() {
  const current = lane.value;
  try {
    const response = await fetch('/api/status', {cache: 'no-store'});
    const gate = (await response.json()).g[current];
    if (current !== lane.value) return;
    statusText.textContent = (gate.ln ? phases[gate.phase] : 'Chưa hiệu chỉnh')
      + (gate.det ? ' · E18 đang phát hiện' : ' · E18 đang trống');
    if (selected !== current) {
      for (const input of form.elements) {
        if (input.name) input.value = gate[input.name];
      }
      selected = current;
    }
    buttons[0].disabled = busy;
    for (const button of buttons.slice(1)) {
      button.disabled = busy || !gate.ln || gate.phase !== 'MAINTENANCE' || !!gate.det;
    }
  } catch {
    statusText.textContent = 'Đang chờ ESP32-S3';
    for (const button of buttons) button.disabled = true;
  }
}

async function command(action) {
  busy = true;
  for (const button of buttons) button.disabled = true;
  const body = new URLSearchParams(action === 'save' ? new FormData(form) : undefined);
  body.set('g', lane.value);
  body.set('action', action);
  try {
    const response = await fetch('/api/calibration', {method: 'POST', body});
    feedback.textContent = await response.text();
  } catch {
    feedback.textContent = 'Kết nối ESP32-S3 bị gián đoạn.';
  } finally {
    busy = false;
    refresh();
  }
}

form.addEventListener('submit', (event) => { event.preventDefault(); command('save'); });
lane.addEventListener('change', refresh);
for (const button of buttons.slice(1)) {
  button.addEventListener('click', () => command(button.dataset.action));
}
refresh();
setInterval(refresh, 1000);
</script>
</html>
)html";
