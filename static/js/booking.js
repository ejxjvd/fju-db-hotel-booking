const guestForm = document.querySelector("#guest");
const cancelOrderBtn = document.querySelector("#cancel-order-btn");
const receiptMsg = document.querySelector("#receipt-msg");
const money = value => "NT$ " + Number(value).toLocaleString("zh-TW", {minimumFractionDigits: 2});
let currentReservationId = null;

guestForm?.addEventListener("submit", async event => {
  event.preventDefault();
  const button = guestForm.querySelector("button");
  if (button.disabled) return;
  const error = document.querySelector("#error");
  error.textContent = "";
  button.disabled = true;
  button.textContent = "訂房處理中…";
  try {
    // 價格與房號由後端決定；同一份表單重試時沿用識別碼。
    const response = await fetch("/api/reservations", {
      method: "POST",
      headers: {"Content-Type": "application/json", "Idempotency-Key": guestForm.dataset.key,
                "X-CSRF-Token": guestForm.dataset.csrf},
      body: JSON.stringify(Object.fromEntries(new FormData(guestForm)))
    });
    const result = await response.json();
    if (!response.ok) {
      error.textContent = result.message || "無法完成訂房。";
      return;
    }
    currentReservationId = result.reservation_id;
    document.querySelector("#reference").textContent = result.reservation_id;
    document.querySelector("#number").textContent = result.room_number;
    document.querySelector("#state").textContent = "待確認（" + result.status + "）";
    document.querySelector("#rate").textContent = money(result.base_price);
    document.querySelector("#amount").textContent = money(result.total_price);
    document.querySelector("#review-code").textContent = result.review_code;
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
    error.textContent = "未收到訂房結果，請先確認訂房狀態，避免重複送出。";
  } finally {
    if (!guestForm.hidden) {
      button.disabled = false;
      button.textContent = "確認訂房";
    }
  }
});

cancelOrderBtn?.addEventListener("click", async () => {
  if (!currentReservationId || cancelOrderBtn.disabled) return;
  if (!confirm("確定取消並刪除此筆未付款訂單？房間將立即釋放。")) return;
  cancelOrderBtn.disabled = true;
  if (receiptMsg) receiptMsg.textContent = "";
  try {
    const res = await fetch("/api/reservations/" + currentReservationId, {
      method: "DELETE",
      headers: {"X-CSRF-Token": guestForm.dataset.csrf}
    });
    const body = await res.json();
    if (receiptMsg) receiptMsg.textContent = body.message || "處理完成。";
    if (res.ok) {
      cancelOrderBtn.hidden = true;
      currentReservationId = null;
      return;
    }
  } catch {
    if (receiptMsg) receiptMsg.textContent = "無法連線至伺服器。";
  }
  cancelOrderBtn.disabled = false;
});
