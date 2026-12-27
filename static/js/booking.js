// 取得訂房頁的表單和結果顯示元素。
const guestForm = document.querySelector("#guest");
// 從網頁取得 roomSwitcher 元素，後面可讀取或更新它。
const roomSwitcher = document.querySelector("#room-switcher");
// 從網頁取得 roomIdInput 元素，後面可讀取或更新它。
const roomIdInput = document.querySelector("#room-id-input");
// 從網頁取得 roomDisplay 元素，後面可讀取或更新它。
const roomDisplay = document.querySelector("#selected-room-display");
// 從網頁取得 cancelOrderBtn 元素，後面可讀取或更新它。
const cancelOrderBtn = document.querySelector("#cancel-order-btn");
// 從網頁取得 receiptMsg 元素，後面可讀取或更新它。
const receiptMsg = document.querySelector("#receipt-msg");
// 建立 money 變數，存放 value => "NT$ " + Number(value).toLocaleString("zh-TW")。
const money = value => "NT$ " + Number(value).toLocaleString("zh-TW");
// 建立 目前訂單 ID 變數，存放 null。
let currentReservationId = null;

// 處理房間選項切換。
roomSwitcher?.addEventListener("change", () => {
  // 建立 opt 變數，存放 roomSwitcher.options[roomSwitcher.selectedIndex]。
  const opt = roomSwitcher.options[roomSwitcher.selectedIndex];
  // 設定表單欄位的值：roomIdInput.value = roomSwitcher.value;。
  roomIdInput.value = roomSwitcher.value;
  // 先判斷 (roomDisplay) roomDisplay.textContent = opt.dataset.label;，符合條件才執行。
  if (roomDisplay) roomDisplay.textContent = opt.dataset.label;
  // 從網頁取得 submitBtn 元素，後面可讀取或更新它。
  const submitBtn = guestForm?.querySelector("button[type=submit]");
  // 先判斷 (submitBtn) submitBtn.textContent = `確認訂房（鎖定 ${opt.dataset.label.replace(" 號房", "")}）…，符合條件才執行。
  if (submitBtn) submitBtn.textContent = `確認訂房（鎖定 ${opt.dataset.label.replace(" 號房", "")}）`;
});

// 在送單前先檢查姓名格式。
const NAME_RE = /^[\p{L}](?:[\p{L}\s'\-·•]{0,38}[\p{L}])?$/u;
// 定義 validateGuestName 函式，讓這段流程可以被呼叫。
function validateGuestName(val, label) {
  // 建立 目前資料 變數，存放 (val || "").normalize("NFKC").trim().replace(/\s+/g, " ")。
  const s = (val || "").normalize("NFKC").trim().replace(/\s+/g, " ");
  // 先判斷 (!s || !NAME_RE.test(s) || /\d/.test(s)) {，符合條件才執行。
  if (!s || !NAME_RE.test(s) || /\d/.test(s)) {
    // 回傳結果或提早結束目前的函式：return `請填寫真實有效的${label}（僅限中英文姓名，不可包含數字或符號）。`;。
    return `請填寫真實有效的${label}（僅限中英文姓名，不可包含數字或符號）。`;
  }
  // 回傳結果或提早結束目前的函式：return "";。
  return "";
}

// 攔截預設表單送出，使用 API 完成訂房。
guestForm?.addEventListener("submit", async event => {
  // 取消表單原本的送出行為，改由 JavaScript 呼叫 API。
  event.preventDefault();
  // 從網頁取得 按鈕 元素，後面可讀取或更新它。
  const button = guestForm.querySelector("button[type=submit]");
  // 暫時停用按鈕，減少重複點擊。
  if (button.disabled) return;
  // 從網頁取得 錯誤資訊 元素，後面可讀取或更新它。
  const error = document.querySelector("#error");
  // 將文字顯示在 錯誤資訊，不當成 HTML 執行。
  error.textContent = "";
  // 讀取使用者填寫的姓名。
  const lnErr = validateGuestName(guestForm.elements.last_name.value, "姓氏");
  // 建立 fnErr 變數，存放 validateGuestName(guestForm.elements.first_name.value, "名字")。
  const fnErr = validateGuestName(guestForm.elements.first_name.value, "名字");
  // 先判斷 (lnErr || fnErr) {，符合條件才執行。
  if (lnErr || fnErr) {
    // 將文字顯示在 錯誤資訊，不當成 HTML 執行。
    error.textContent = lnErr || fnErr;
    // 回傳結果或提早結束目前的函式：return;。
    return;
  }
  // 控制按鈕／欄位是否停用，避免操作期間重複送出。
  button.disabled = true;
  // 將文字顯示在 按鈕，不當成 HTML 執行。
  button.textContent = "訂房處理中…";
  // 嘗試執行可能失敗的操作。
  try {
    // 將預訂資料送給 Flask，後端會重新查價及鎖定房間。
    const response = await fetch("/api/reservations", {
      // 指定 HTTP 請求的方法：method: "POST",。
      method: "POST",
      // 設定請求標頭，例如 JSON 格式與 CSRF 權杖。
      headers: {
        // 執行這一步操作或提供參數："Content-Type": "application/json",。
        "Content-Type": "application/json",
        // 執行這一步操作或提供參數："Idempotency-Key": guestForm.dataset.key,。
        "Idempotency-Key": guestForm.dataset.key,
        // 執行這一步操作或提供參數："X-CSRF-Token": guestForm.dataset.csrf,。
        "X-CSRF-Token": guestForm.dataset.csrf,
      },
      // 將資料轉成 JSON 字串，供後端解析。
      body: JSON.stringify(Object.fromEntries(new FormData(guestForm))),
    });
    // 根據後端回應顯示成功或錯誤。
    const result = await response.json();
    // 先判斷 (!response.ok) {，符合條件才執行。
    if (!response.ok) {
      // 將文字顯示在 錯誤資訊，不當成 HTML 執行。
      error.textContent = result.message || "無法完成訂房。";
      // 回傳結果或提早結束目前的函式：return;。
      return;
    }
    // 執行這一步操作或提供參數：currentReservationId = result.reservation_id;。
    currentReservationId = result.reservation_id;
    // 將文字顯示在 document.querySelector("#reference")，不當成 HTML 執行。
    document.querySelector("#reference").textContent = result.reservation_id;
    // 將文字顯示在 document.querySelector("#number")，不當成 HTML 執行。
    document.querySelector("#number").textContent = `${result.floor || ""} · ${result.room_number} 號房`;
    // 將文字顯示在 document.querySelector("#state")，不當成 HTML 執行。
    document.querySelector("#state").textContent = `已確認（${result.status} · 現場付款）`;
    // 將文字顯示在 document.querySelector("#rate")，不當成 HTML 執行。
    document.querySelector("#rate").textContent = money(result.base_price);
    // 將文字顯示在 document.querySelector("#amount")，不當成 HTML 執行。
    document.querySelector("#amount").textContent = money(result.total_price);
    // 提供成功後的訂單操作。
    if (cancelOrderBtn) {
      // 控制 cancelOrderBtn 是否隱藏。
      cancelOrderBtn.hidden = false;
      // 控制按鈕／欄位是否停用，避免操作期間重複送出。
      cancelOrderBtn.disabled = false;
    }
    // 先判斷 (receiptMsg) receiptMsg.textContent = "";，符合條件才執行。
    if (receiptMsg) receiptMsg.textContent = "";
    // 執行這一步操作或提供參數：guestForm.reset();。
    guestForm.reset();
    // 控制 guestForm 是否隱藏。
    guestForm.hidden = true;
    // 控制 document.querySelector("#receipt") 是否隱藏。
    document.querySelector("#receipt").hidden = false;
    // 從網頁取得 title 元素，後面可讀取或更新它。
    const title = document.querySelector("#title");
    // 將文字顯示在 title，不當成 HTML 執行。
    title.textContent = "訂房成功";
    // 執行這一步操作或提供參數：title.focus();。
    title.focus();
  // 捕捉錯誤，讓網頁可以顯示失敗原因。
  } catch {
    // 將文字顯示在 錯誤資訊，不當成 HTML 執行。
    error.textContent = "未收到訂房結果，請先至「我的訂房」確認狀態，避免重複送出。";
  // 無論成功或失敗，都執行最後的狀態清理。
  } finally {
    // 先判斷 (!guestForm.hidden) {，符合條件才執行。
    if (!guestForm.hidden) {
      // 控制按鈕／欄位是否停用，避免操作期間重複送出。
      button.disabled = false;
      // 將文字顯示在 按鈕，不當成 HTML 執行。
      button.textContent = "確認訂房";
    }
  }
});

// 綁定網頁事件，使用者操作時執行這段程式。
cancelOrderBtn?.addEventListener("click", async () => {
  // 先判斷 (!currentReservationId || cancelOrderBtn.disabled) return;，符合條件才執行。
  if (!currentReservationId || cancelOrderBtn.disabled) return;
  // 先判斷 (!confirm("確定取消此筆訂房？房間將立即釋放。")) return;，符合條件才執行。
  if (!confirm("確定取消此筆訂房？房間將立即釋放。")) return;
  // 控制按鈕／欄位是否停用，避免操作期間重複送出。
  cancelOrderBtn.disabled = true;
  // 先判斷 (receiptMsg) receiptMsg.textContent = "";，符合條件才執行。
  if (receiptMsg) receiptMsg.textContent = "";
  // 嘗試執行可能失敗的操作。
  try {
    // 向後端 API 發送 HTTP 請求，取得 res。
    const res = await fetch(`/api/reservations/${currentReservationId}/cancel`, {
      // 指定 HTTP 請求的方法：method: "POST",。
      method: "POST",
      // 設定請求標頭，例如 JSON 格式與 CSRF 權杖。
      headers: { "Content-Type": "application/json", "X-CSRF-Token": guestForm.dataset.csrf },
      // 將資料轉成 JSON 字串，供後端解析。
      body: JSON.stringify({}),
    });
    // 把 HTTP 回應解析為 JSON，供網頁使用。
    const body = await res.json();
    // 先判斷 (receiptMsg) receiptMsg.textContent = body.message || "處理完成。";，符合條件才執行。
    if (receiptMsg) receiptMsg.textContent = body.message || "處理完成。";
    // 先判斷 (res.ok) {，符合條件才執行。
    if (res.ok) {
      // 控制 cancelOrderBtn 是否隱藏。
      cancelOrderBtn.hidden = true;
      // 將文字顯示在 document.querySelector("#state")，不當成 HTML 執行。
      document.querySelector("#state").textContent = "已取消（Cancelled）";
      // 回傳結果或提早結束目前的函式：return;。
      return;
    }
  // 捕捉錯誤，讓網頁可以顯示失敗原因。
  } catch {
    // 先判斷 (receiptMsg) receiptMsg.textContent = "無法連線至伺服器。";，符合條件才執行。
    if (receiptMsg) receiptMsg.textContent = "無法連線至伺服器。";
  }
  // 控制按鈕／欄位是否停用，避免操作期間重複送出。
  cancelOrderBtn.disabled = false;
});
