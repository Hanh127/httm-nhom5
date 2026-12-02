const fmtMoney = (v) => `${Number(v || 0).toLocaleString("vi-VN")}đ`;

async function api(url, options = {}) {
  const res = await fetch(url, {
    headers: { "Content-Type": "application/json" },
    ...options,
  });
  const data = await res.json().catch(() => ({}));
  if (!res.ok) throw new Error(data.detail || "Lỗi kết nối máy chủ");
  return data;
}

function switchSection(sectionId, btn) {
  document.querySelectorAll(".page-section").forEach((el) => el.classList.remove("active"));
  document.querySelectorAll(".nav-item").forEach((el) => el.classList.remove("active"));
  document.getElementById(sectionId).classList.add("active");
  if (btn) btn.classList.add("active");
}

function quickTopSearch() {
  const q = document.getElementById("topSearchInput").value.trim();
  switchSection("secMembers", document.querySelectorAll(".nav-item")[2]);
  document.getElementById("searchQuery").value = q;
  searchLostCard();
}

function updateClock() {
  const d = new Date();
  const hh = String(d.getHours()).padStart(2, "0");
  const mm = String(d.getMinutes()).padStart(2, "0");
  const dd = String(d.getDate()).padStart(2, "0");
  const mo = String(d.getMonth() + 1).padStart(2, "0");
  const el = document.getElementById("clockNow");
  if (el) el.textContent = `${hh}:${mm} · ${dd}/${mo}/${d.getFullYear()}`;
}
setInterval(updateClock, 10000);
updateClock();

async function loadInitialState() {
  try {
    const data = await api("/api/dashboard/state");
    renderState(data);
  } catch (e) {
    // ignore while server restarts
  }
}

function connectWS() {
  const proto = location.protocol === "https:" ? "wss:" : "ws:";
  const ws = new WebSocket(`${proto}//${location.host}/ws`);
  const badge = document.getElementById("wsStatus");

  ws.onopen = () => {
    badge.textContent = "Real-time: Đang hoạt động";
    badge.className = "pill ok";
  };
  ws.onmessage = (ev) => {
    const msg = JSON.parse(ev.data);
    if (msg.event === "state_update") renderState(msg.data);
  };
  ws.onclose = () => {
    badge.textContent = "Chế độ HTTP";
    badge.className = "pill warn";
    setTimeout(connectWS, 3000);
  };
}

function renderState(s) {
  const alertEl = document.getElementById("alertBanner");
  if (s.last_alert) {
    alertEl.textContent = `⚠ ${s.last_alert.message} (${s.last_alert.time})`;
    alertEl.classList.add("show");
  } else {
    alertEl.classList.remove("show");
  }

  const total = Math.max(1, s.total_slots);
  const occupiedCount = s.total_slots - s.empty_count;
  const occPct = Math.round((occupiedCount / total) * 100);
  const emptyPct = 100 - occPct;

  document.getElementById("kpiTotal").textContent = s.total_slots;
  document.getElementById("kpiOccupied").textContent = occupiedCount;
  document.getElementById("kpiOccPct").textContent = `${occPct}%`;
  document.getElementById("barOcc").style.width = `${occPct}%`;

  document.getElementById("kpiEmpty").textContent = s.empty_count;
  document.getElementById("kpiEmptyPct").textContent = `${emptyPct}%`;
  document.getElementById("barEmpty").style.width = `${emptyPct}%`;

  document.getElementById("kpiRevenue").textContent = fmtMoney(s.revenue.total_revenue);
  document.getElementById("lightPill").textContent = `Đèn PWM: ${s.lighting.pwm_percent}% (${s.lighting.label})`;

  const now = new Date();
  document.getElementById("updateTimePill").textContent =
    `● Cập nhật: ${String(now.getHours()).padStart(2, "0")}:${String(now.getMinutes()).padStart(2, "0")}`;

  const svgCount = document.getElementById("completedCountSvg");
  if (svgCount) svgCount.textContent = `${s.revenue.completed_count || 0} xe`;
  const bellCount = document.getElementById("bellCount");
  if (bellCount) bellCount.textContent = s.logs.filter((l) => l.level !== "info").length;

  const TOP_DOWN_CAR_SVG = (color) => `
    <svg class="bay-car-svg" viewBox="0 0 60 110">
      <rect x="6" y="8" width="48" height="94" rx="14" fill="${color}" stroke="#0f172a" stroke-width="2"/>
      <rect x="11" y="24" width="38" height="18" rx="5" fill="#1e293b"/>
      <rect x="13" y="46" width="34" height="28" rx="6" fill="rgba(255,255,255,0.22)"/>
      <rect x="12" y="78" width="36" height="12" rx="4" fill="#1e293b"/>
      <rect x="10" y="9" width="10" height="4" rx="2" fill="#fef08a"/>
      <rect x="40" y="9" width="10" height="4" rx="2" fill="#fef08a"/>
    </svg>`;

  const carColors = ["#f8fafc", "#3b82f6", "#e2e8f0", "#ef4444"];
  window.__currentSlots = s.slots;
  document.getElementById("baysRow").innerHTML = s.slots
    .map((slot, i) => {
      const centerContent =
        slot.status === "empty"
          ? `<div class="bay-empty-mark">P<span>TRỐNG</span></div>`
          : TOP_DOWN_CAR_SVG(carColors[i % carColors.length]);
      return `
        <div class="bay ${slot.status}" onclick="cycleSlot(${slot.slot_id})" title="Click để đổi trạng thái ô 0${slot.slot_id}">
          <div class="bay-led"></div>
          <div class="bay-num">0${slot.slot_id}</div>
          ${centerContent}
          <div class="bay-dist">${Number(slot.distance_cm).toFixed(0)} cm</div>
        </div>`;
    })
    .join("");

  document.getElementById("barIn").className = `barrier-bar ${s.gate_barrier.in === "open" ? "open" : ""}`;
  document.getElementById("barOut").className = `barrier-bar ${s.gate_barrier.out === "open" ? "open" : ""}`;

  // Member spotlight card (show selected member: Thơ, Hạnh, Thắng)
  window.__allCards = s.cards;
  renderSpotlightMember();

  renderGate("In", s.gate_alpr.in, s.gate_barrier.in);
  renderGate("Out", s.gate_alpr.out, s.gate_barrier.out);

  document.getElementById("activeBody").innerHTML = s.active_sessions
    .map(
      (row) => `
      <tr>
        <td>#${row.id}</td>
        <td><code>${row.rfid_uid}</code></td>
        <td>${row.card_type === "member" ? "Thành viên" : "Vãng lai"}</td>
        <td><strong>${row.plate_in}</strong></td>
        <td>${row.time_in}</td>
        <td>${row.status}</td>
        <td>${fmtMoney(row.fee)}</td>
        <td>
          ${
            row.status === "awaiting_cash" || row.card_type === "guest"
              ? `<button class="success" onclick="confirmCash(${row.id})">Xác nhận thu tiền</button>`
              : "-"
          }
        </td>
      </tr>`
    )
    .join("");

  document.getElementById("cardsBody").innerHTML = s.cards
    .map(
      (c) => `
      <tr>
        <td><code>${c.rfid_uid}</code></td>
        <td>${c.card_type === "member" ? "Thành viên" : "Vãng lai"}</td>
        <td>${c.full_name || c.label}</td>
        <td>${c.registered_plate || "-"}</td>
        <td>${c.is_locked ? '<span class="badge danger">ĐÃ KHÓA</span>' : '<span class="badge ok">Hoạt động</span>'}</td>
        <td>
          <button class="${c.is_locked ? "success" : "danger"}" onclick="toggleLock('${c.rfid_uid}')">
            ${c.is_locked ? "Mở khóa" : "Khóa thẻ"}
          </button>
        </td>
      </tr>`
    )
    .join("");

  document.getElementById("historyBody").innerHTML = s.recent_sessions
    .map(
      (r) => `
      <tr>
        <td>#${r.id}</td>
        <td><code>${r.rfid_uid}</code></td>
        <td>${r.vehicle_type === "xe_tai" ? "Xe tải" : "Ô tô"}</td>
        <td>${r.plate_in}</td>
        <td>${r.plate_out || "-"}</td>
        <td>${r.time_in}</td>
        <td>${r.time_out || "-"}</td>
        <td>${fmtMoney(r.fee)}</td>
        <td>${r.payment_method || r.status}</td>
      </tr>`
    )
    .join("");

  document.getElementById("logList").innerHTML = s.logs.length
    ? s.logs
        .map(
          (l) => `
          <div class="log-item">
            <span><span class="dot ${l.level === "danger" ? "red" : l.level === "warning" ? "amber" : "green"}"></span>${l.message}</span>
            <span style="color:var(--muted); white-space:nowrap;">${l.created_at.slice(11, 16)}</span>
          </div>`
        )
        .join("")
    : `<div class="log-item"><span><span class="dot green"></span>Cổng vào/ra hoạt động bình thường</span><span>--:--</span></div>`;
}

function renderGate(suffix, alpr, barrier) {
  document.getElementById(`plate${suffix}`).textContent = alpr.plate_number || "--";
  document.getElementById(`vtype${suffix}`).textContent = alpr.vehicle_label || "--";
  const badge = document.getElementById(`badgeGate${suffix}`);
  badge.textContent = barrier === "open" ? "ĐANG MỞ" : "ĐÓNG";
  badge.className = `badge ${barrier === "open" ? "ok" : "info"}`;
  const imgEl = document.getElementById(`img${suffix}`);
  if (alpr.image_url) {
    imgEl.src = alpr.image_url;
    imgEl.style.display = "block";
  } else {
    imgEl.style.display = "none";
  }
}

async function simulateGateIn() {
  const plate = document.getElementById("simPlateIn").value.trim() || "60D4-11418";
  const vtype = document.getElementById("simVtypeIn").value;
  const uid = document.getElementById("simRfidIn").value;
  try {
    await api("/api/alpr/event", {
      method: "POST",
      body: JSON.stringify({ gate: "in", vehicle_type: vtype, plate_number: plate, confidence: 0.95 }),
    });
    await api("/api/gate/rfid", {
      method: "POST",
      body: JSON.stringify({ gate: "in", rfid_uid: uid, plate_override: plate, vehicle_type_override: vtype }),
    });
  } catch (e) {
    alert(e.message);
  }
}

async function simulateGateOut() {
  const plate = document.getElementById("simPlateOut").value.trim() || "60D4-11418";
  const uid = document.getElementById("simRfidOut").value;
  try {
    await api("/api/alpr/event", {
      method: "POST",
      body: JSON.stringify({ gate: "out", vehicle_type: "oto", plate_number: plate, confidence: 0.94 }),
    });
    const res = await api("/api/gate/rfid", {
      method: "POST",
      body: JSON.stringify({ gate: "out", rfid_uid: uid, plate_override: plate }),
    });
    if (res.action === "awaiting_cash") {
      alert(`Khách vãng lai cần thu ${fmtMoney(res.fee)}. Vui lòng bấm "Xác nhận thu tiền" ở bảng bên dưới!`);
    }
  } catch (e) {
    alert(e.message);
  }
}

async function confirmCash(sessionId) {
  await api("/api/gate/confirm-cash", { method: "POST", body: JSON.stringify({ session_id: sessionId }) });
}
async function manualOpen(gate) {
  await api("/api/gate/manual-open", { method: "POST", body: JSON.stringify({ gate }) });
}
async function closeGate(gate) {
  await api(`/api/gate/close/${gate}`, { method: "POST" });
}
async function toggleLock(uid) {
  await api(`/api/cards/${encodeURIComponent(uid)}/toggle-lock`, { method: "POST" });
}

async function searchLostCard() {
  const q = document.getElementById("searchQuery").value.trim();
  const data = await api(`/api/sessions/search?q=${encodeURIComponent(q)}`);
  const box = document.getElementById("searchResultBox");
  if (!data.items.length) {
    box.innerHTML = `<p style="color:var(--muted); font-size:0.85rem;">Không tìm thấy lượt gửi xe khớp với "${q}".</p>`;
    return;
  }
  box.innerHTML = data.items
    .map(
      (item) => `
      <div class="card" style="margin-bottom:8px; display:flex; justify-content:space-between; align-items:center;">
        <div>
          <strong>Biển số: ${item.plate_in}</strong> | Thẻ: <code>${item.rfid_uid}</code> (${item.status})<br/>
          <span style="font-size:0.8rem; color:var(--muted);">Vào: ${item.time_in} | Ra: ${item.time_out || "Chưa ra"}</span>
        </div>
        ${item.image_in ? `<img src="${item.image_in}" style="height:56px;border-radius:6px;" />` : ""}
      </div>`
    )
    .join("");
}

async function simulateSlotsRandom() {
  const statuses = ["empty", "occupied", "misaligned"];
  const slots = [1, 2, 3, 4].map((id) => {
    const st = statuses[Math.floor(Math.random() * statuses.length)];
    return { slot_id: id, status: st, distance_cm: st === "empty" ? 45.2 : 11.4 };
  });
  await api("/api/slots/update", { method: "POST", body: JSON.stringify({ slots }) });
}

async function simulateLighting(lux, pwm) {
  await api("/api/lighting/update", { method: "POST", body: JSON.stringify({ lux, pwm_percent: pwm, mode: "auto" }) });
}

let autoSimTimer = null;
async function cycleSlot(slotId) {
  const slots = (window.__currentSlots || []).map((s) => ({
    slot_id: s.slot_id,
    status: s.status,
    distance_cm: s.distance_cm,
  }));
  const target = slots.find((s) => s.slot_id === slotId);
  if (!target) return;
  const order = ["empty", "occupied", "misaligned"];
  const next = order[(order.indexOf(target.status) + 1) % order.length];
  target.status = next;
  target.distance_cm = next === "empty" ? 46.0 : next === "occupied" ? 12.5 : 22.0;
  await api("/api/slots/update", { method: "POST", body: JSON.stringify({ slots }) });
}

function toggleAutoSim() {
  const btn = document.getElementById("simToggleBtn");
  if (autoSimTimer) {
    clearInterval(autoSimTimer);
    autoSimTimer = null;
    btn.textContent = "▶ Mô phỏng";
    btn.className = "primary";
    return;
  }
  btn.textContent = "⏸ Dừng";
  btn.className = "danger";
  simulateSlotsRandom();
  autoSimTimer = setInterval(simulateSlotsRandom, 3000);
}

function renderSpotlightMember() {
  const cards = window.__allCards || [];
  const sel = document.getElementById("spotMemberSelect");
  const sid = sel ? sel.value : "24050094";
  const m = cards.find((c) => c.student_id === sid) || cards.find((c) => c.card_type === "member");
  if (!m) return;
  const parts = (m.full_name || "TV").trim().split(" ");
  const initials = parts.slice(-2).map((w) => w[0]).join("").toUpperCase();
  document.getElementById("spotAvatar").textContent = initials;
  document.getElementById("spotName").textContent = m.full_name;
  document.getElementById("spotMssv").textContent = `MSSV: ${m.student_id || "--"}`;
  document.getElementById("spotRfid").textContent = m.rfid_uid;
  document.getElementById("spotPlate").textContent = m.registered_plate || "--";
  document.getElementById("spotBalance").textContent = fmtMoney(m.balance);
  const stBadge = document.getElementById("latestStatusBadge");
  if (m.is_locked) {
    stBadge.textContent = "ĐÃ KHÓA";
    stBadge.className = "badge danger";
  } else {
    stBadge.textContent = "Đang hoạt động";
    stBadge.className = "badge ok";
  }
}

loadInitialState();
connectWS();
setInterval(loadInitialState, 5000);
