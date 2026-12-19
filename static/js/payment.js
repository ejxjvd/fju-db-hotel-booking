const payment = document.querySelector("#payment");
const deleteBtn = document.querySelector("#delete-order");

payment?.addEventListener("submit", async event => {
  event.preventDefault();
  const button = payment.querySelector("button[type=submit]");
  if (button.disabled) return;
  button.disabled = true;
  if (deleteBtn) deleteBtn.disabled = true;
  button.textContent = "正在確認付款…";
  const error = document.querySelector("#error");
  error.textContent = "";
  try {
    // 金額直接取自訂房紀錄，瀏覽器只提交編號與模擬方式。
    const response = await fetch("/api/payments", {
      method: "POST",
      headers: {"Content-Type": "application/json", "X-CSRF-Token": payment.dataset.csrf},
      body: JSON.stringify({
        reservation_id: payment.dataset.id,
        payment_method: payment.elements.payment_method.value
      })
    });
    if (response.ok) {
      // 使用 GET 重新讀取已提交的付款明細，重新整理不會再次送出付款。
      location.reload();
      return;
    }
    error.textContent = (await response.json()).message || "無法完成付款。";
    if (response.status === 400) {
      button.disabled = false;
      if (deleteBtn) deleteBtn.disabled = false;
      button.textContent = "確認付款";
      return;
    }
  } catch {
    error.textContent = "未收到付款結果，請重新載入確認狀態。";
  }
  const reload = document.createElement("button");
  reload.type = "button";
  reload.className = "btn w-100";
  reload.textContent = "重新載入";
  reload.onclick = () => location.reload();
  button.replaceWith(reload);
});

deleteBtn?.addEventListener("click", async () => {
  if (!payment || deleteBtn.disabled) return;
  if (!confirm("確定要取消並刪除此筆未付款訂單嗎？刪除後房間將立即釋放。")) return;
  deleteBtn.disabled = true;
  const submitBtn = payment.querySelector("button[type=submit]");
  if (submitBtn) submitBtn.disabled = true;
  const error = document.querySelector("#error");
  error.textContent = "";
  try {
    const response = await fetch("/api/reservations/" + payment.dataset.id, {
      method: "DELETE",
      headers: {"X-CSRF-Token": payment.dataset.csrf}
    });
    const body = await response.json();
    if (response.ok) {
      payment.innerHTML = "";
      const done = document.createElement("p");
      done.className = "simulation mb-3";
      done.textContent = body.message || "未付款訂單已取消並刪除。";
      const home = document.createElement("a");
      home.className = "btn w-100";
      home.href = "/ai-booking";
      home.textContent = "返回 AI 直接訂房";
      payment.append(done, home);
      return;
    }
    error.textContent = body.message || "無法刪除訂單。";
  } catch {
    error.textContent = "連線中斷，請重新載入頁面確認訂單狀態。";
  }
  deleteBtn.disabled = false;
  if (submitBtn) submitBtn.disabled = false;
});
