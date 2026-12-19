const guestForm = document.querySelector("#guest");
const roomSwitcher = document.querySelector("#room-switcher");
const roomIdInput = document.querySelector("#room-id-input");
const roomDisplay = document.querySelector("#selected-room-display");
const cancelOrderBtn = document.querySelector("#cancel-order-btn");
const receiptMsg = document.querySelector("#receipt-msg");
const money = value => "NT$ " + Number(value).toLocaleString("zh-TW");
let currentReservationId = null;

roomSwitcher?.addEventListener("change", () => {
  const opt = roomSwitcher.options[roomSwitcher.selectedIndex];
  roomIdInput.value = roomSwitcher.value;
  if (roomDisplay) roomDisplay.textContent = opt.dataset.label;
  const submitBtn = guestForm?.querySelector("button[type=submit]");
  if (submitBtn) submitBtn.textContent = `確認訂房（鎖定 ${opt.dataset.label.replace(" 號房", "")}）`;
});

const NAME_RE = /^[\p{L}](?:[\p{L}\s'\-·•]{0,38}[\p{L}])?$/u;
function validateGuestName(val, label) {
  const s = (val || "").normalize("NFKC").trim().replace(/\s+/g, " ");
  if (!s || !NAME_RE.test(s) || /\d/.test(s)) {
    return `請填寫真實有效的${label}（僅限中英文姓名，不可包含數字或符號）。`;
  }
  return "";
}

guestForm?.addEventListener("submit", async event => {
  event.preventDefault();
  const button = guestForm.querySelector("button[type=submit]");
  if (button.disabled) return;
  const error = document.querySelector("#error");
  error.textContent = "";
  const lnErr = validateGuestName(guestForm.elements.last_name.value, "姓氏");
  const fnErr = validateGuestName(guestForm.elements.first_name.value, "名字");
  if (lnErr || fnErr) {
    error.textContent = lnErr || fnErr;
    return;
  }
  button.disabled = true;
  button.textContent = "訂房處理中…";
  try {
    const response = await fetch("/api/reservations", {
      method: "POST",
      headers: {
        "Content-Type": "application/json",
        "Idempotency-Key": guestForm.dataset.key,
        "X-CSRF-Token": guestForm.dataset.csrf,
      },
      body: JSON.stringify(Object.fromEntries(new FormData(guestForm))),
    });
    const result = await response.json();
    if (!response.ok) {
      error.textContent = result.message || "無法完成訂房。";
      return;
    }
    currentReservationId = result.reservation_id;
    document.querySelector("#reference").textContent = result.reservation_id;
    document.querySelector("#number").textContent = `${result.floor || ""} · ${result.room_number} 號房`;
    document.querySelector("#state").textContent = `已確認（${result.status} · 現場付款）`;
    document.querySelector("#rate").textContent = money(result.base_price);
    document.querySelector("#amount").textContent = money(result.total_price);
    if (cancelOrderBtn) {
      cancelOrderBtn.hidden = false;
      cancelOrderBtn.disabled = false;
    }
    if (receiptMsg) receiptMsg.textContent = "";
    guestForm.reset();
    guestForm.hidden = true;
    document.querySelector("#receipt").hidden = false;
    const title = document.querySelector("#title");
    title.textContent = "訂房成功";
    title.focus();
  } catch {
    error.textContent = "未收到訂房結果，請先至「我的訂房」確認狀態，避免重複送出。";
  } finally {
    if (!guestForm.hidden) {
      button.disabled = false;
      button.textContent = "確認訂房";
    }
  }
});

cancelOrderBtn?.addEventListener("click", async () => {
  if (!currentReservationId || cancelOrderBtn.disabled) return;
  if (!confirm("確定取消此筆訂房？房間將立即釋放。")) return;
  cancelOrderBtn.disabled = true;
  if (receiptMsg) receiptMsg.textContent = "";
  try {
    const res = await fetch(`/api/reservations/${currentReservationId}/cancel`, {
      method: "POST",
      headers: { "Content-Type": "application/json", "X-CSRF-Token": guestForm.dataset.csrf },
      body: JSON.stringify({}),
    });
    const body = await res.json();
    if (receiptMsg) receiptMsg.textContent = body.message || "處理完成。";
    if (res.ok) {
      cancelOrderBtn.hidden = true;
      document.querySelector("#state").textContent = "已取消（Cancelled）";
      return;
    }
  } catch {
    if (receiptMsg) receiptMsg.textContent = "無法連線至伺服器。";
  }
  cancelOrderBtn.disabled = false;
});
