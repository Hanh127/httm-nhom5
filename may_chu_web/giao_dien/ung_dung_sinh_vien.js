const fmtMoney = (v) => `${Number(v || 0).toLocaleString("vi-VN")}đ`;
let currentMember = null;

function getApiBase() {
  const saved = (localStorage.getItem("bdu_server_url") || "").trim().replace(/\/+$/, "");
  if (saved) return saved;
  // If opened from FastAPI server (e.g. :8000), use relative API path
  if ((location.protocol === "http:" || location.protocol === "https:") && location.port !== "") {
    return "";
  }
  return "http://192.168.1.100:8000";
}

function saveServerUrl() {
  const val = document.getElementById("serverUrlInput").value.trim().replace(/\/+$/, "");
  localStorage.setItem("bdu_server_url", val);
  const serverInput = document.getElementById("serverUrlInput");
if (serverInput) serverInput.value = localStorage.getItem("bdu_server_url") || "";
loadMember();
}

function switchMobileTab(tabId, btn) {
  document.querySelectorAll(".m-tab").forEach((el) => el.classList.remove("active"));
  document.querySelectorAll(".mobile-nav button").forEach((el) => el.classList.remove("active"));
  document.getElementById(tabId).classList.add("active");
  if (btn) btn.classList.add("active");
}

async function loadMember(silent = false) {
  const sid = document.getElementById("studentIdInput").value.trim();
  if (!sid) return;
  try {
    const res = await fetch(`${getApiBase()}/api/member/${encodeURIComponent(sid)}`);
    const data = await res.json();
    if (!res.ok) throw new Error(data.detail || "Không tìm thấy tài khoản");
    currentMember = data.member;
    renderMember(data);
  } catch (e) {
    if (!silent) {
      alert(`Không kết nối được máy chủ (${getApiBase() || location.origin}).\nVào tab Tài khoản để kiểm tra lại IP laptop!`);
    }
  }
}

function renderMember(data) {
  const m = data.member;
  const parts = m.full_name.trim().split(" ");
  const shortName = parts.slice(-2).join(" ");
  const initials = parts.slice(-2).map((w) => w[0]).join("").toUpperCase();

  document.getElementById("mShortName").textContent = shortName;
  document.getElementById("mAvatar").textContent = initials;
  document.getElementById("mName").textContent = m.full_name;
  document.getElementById("mSid").textContent = `MSSV: ${m.student_id}`;
  document.getElementById("mRole").textContent = `Loại thẻ: ${m.role}`;
  document.getElementById("mRfid").textContent = m.rfid_uid;
  document.getElementById("mPlate").textContent = m.registered_plate;
  document.getElementById("mBalance").textContent = fmtMoney(m.balance);

  const stBadge = document.getElementById("mCardStatus");
  const lockBtn = document.getElementById("mLockBtn");
  if (m.is_locked) {
    stBadge.textContent = "ĐÃ KHÓA";
    stBadge.className = "badge danger";
    lockBtn.textContent = "Mở khóa thẻ";
    lockBtn.className = "success";
  } else {
    stBadge.textContent = "Đang hoạt động";
    stBadge.className = "badge ok";
    lockBtn.textContent = "Khóa thẻ khẩn cấp";
    lockBtn.className = "danger";
  }

  // Occupancy ring
  const occupied = data.total_slots - data.empty_count;
  const pct = Math.round((occupied / Math.max(1, data.total_slots)) * 100);
  const ring = document.getElementById("mRing");
  ring.textContent = `${pct}%`;
  ring.style.background = `conic-gradient(#16a34a ${pct * 3.6}deg, #e2e8f0 0deg)`;
  document.getElementById("mOccupiedText").textContent = `${occupied} / ${data.total_slots}`;
  document.getElementById("mEmptyText").textContent = `Còn trống ${data.empty_count} chỗ`;
  document.getElementById("mEmptyBadge").textContent = `Còn trống ${data.empty_count}/${data.total_slots}`;

  // History lists
  document.getElementById("mSessionsList").innerHTML = data.sessions.length
    ? data.sessions
        .map(
          (s) => `
          <div class="log-item">
            <span><strong>${s.plate_in}</strong> (${s.time_in})</span>
            <strong>${fmtMoney(s.fee)}</strong>
          </div>`
        )
        .join("")
    : `<div style="color:var(--muted);">Chưa có lượt gửi xe.</div>`;

  document.getElementById("mTxList").innerHTML = data.transactions.length
    ? data.transactions
        .map(
          (t) => `
          <div class="log-item">
            <span>${t.description}</span>
            <strong style="color:${t.amount > 0 ? "var(--green)" : "var(--red)"};">${t.amount > 0 ? "+" : ""}${fmtMoney(t.amount)}</strong>
          </div>`
        )
        .join("")
    : `<div style="color:var(--muted);">Chưa có giao dịch ví.</div>`;
}

async function topup(amount) {
  if (!currentMember) {
    alert("Chưa kết nối được máy chủ. Vui lòng vào tab Tài khoản nhập IP laptop rồi bấm Lưu IP!");
    return;
  }
  const res = await fetch(`${getApiBase()}/api/member/topup`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ student_id: currentMember.student_id, amount }),
  });
  if (res.ok) {
    await loadMember();
    switchMobileTab("mTabHome", document.querySelectorAll(".mobile-nav button")[0]);
  }
}

async function toggleMyCard() {
  if (!currentMember) {
    alert("Chưa kết nối được máy chủ. Vui lòng vào tab Tài khoản nhập IP laptop rồi bấm Lưu IP!");
    return;
  }
  const res = await fetch(`${getApiBase()}/api/cards/${encodeURIComponent(currentMember.rfid_uid)}/toggle-lock`, {
    method: "POST",
  });
  if (res.ok) await loadMember();
}

const serverInput = document.getElementById("serverUrlInput");
if (serverInput) serverInput.value = localStorage.getItem("bdu_server_url") || "";
loadMember(true);
