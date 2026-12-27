// 取得訂單查詢頁的 DOM 元素。
const form = document.querySelector("#lookup-form");
// 從網頁取得 tabs 元素，後面可讀取或更新它。
const tabs = document.querySelectorAll(".mode-tab");
// 從網頁取得 emailField 元素，後面可讀取或更新它。
const emailField = document.querySelector("#email-field");
// 從網頁取得 idField 元素，後面可讀取或更新它。
const idField = document.querySelector("#id-field");
// 從網頁取得 msgEl 元素，後面可讀取或更新它。
const msgEl = document.querySelector("#lookup-msg");
// 從網頁取得 resultEl 元素，後面可讀取或更新它。
const resultEl = document.querySelector("#bookings-result");

// 記錄目前的查詢模式。
let activeMode = "email";
// 建立 lastCreds 變數，存放 {}。
let lastCreds = {};

// 執行這一步操作或提供參數：tabs.forEach(tab => {。
tabs.forEach(tab => {
  // 切換依訂單編號或 Email 查詢。
  tab.addEventListener("click", () => {
    // 執行這一步操作或提供參數：activeMode = tab.dataset.mode;。
    activeMode = tab.dataset.mode;
    // 修改元素 CSS 類別，讓畫面顯示對應狀態。
    tabs.forEach(t => t.classList.toggle("active", t === tab));
    // 控制 emailField 是否隱藏。
    emailField.hidden = activeMode !== "email";
    // 控制 idField 是否隱藏。
    idField.hidden = activeMode !== "id";
    // 執行這一步操作或提供參數：form.elements.email.required = activeMode === "email";。
    form.elements.email.required = activeMode === "email";
    // 執行這一步操作或提供參數：form.elements.reservation_id.required = activeMode === "id";。
    form.elements.reservation_id.required = activeMode === "id";
  });
});

// 將訂單狀態轉為畫面用的顯示文字。
const STATUS_BADGE = {
  // 提供 Confirmed 欄位： { label: "已確認（現場付款）", cls: "st-occupied" },。
  Confirmed: { label: "已確認（現場付款）", cls: "st-occupied" },
  // 提供 Pending 欄位： { label: "待確認", cls: "st-cleaning" },。
  Pending: { label: "待確認", cls: "st-cleaning" },
  // 提供 Completed 欄位： { label: "已完成住宿", cls: "st-available" },。
  Completed: { label: "已完成住宿", cls: "st-available" },
  // 提供 Cancelled 欄位： { label: "已取消", cls: "st-maintenance" },。
  Cancelled: { label: "已取消", cls: "st-maintenance" },
};

// 把後端提供的訂單資料畫成卡片。
function renderBookings(bookings) {
  // 更新 HTML 容器的內容：resultEl.innerHTML = "";。
  resultEl.innerHTML = "";
  // 先判斷 (!bookings.length) {，符合條件才執行。
  if (!bookings.length) {
    // 將文字顯示在 resultEl，不當成 HTML 執行。
    resultEl.textContent = "目前沒有符合條件的訂房紀錄。";
    // 回傳結果或提早結束目前的函式：return;。
    return;
  }
  // 新建 grid 網頁元素，用來顯示資料。
  const grid = document.createElement("div");
  // 執行這一步操作或提供參數：grid.className = "bookings-list";。
  grid.className = "bookings-list";

  // 逐筆建立訂單內容。
  for (const b of bookings) {
    // 新建 卡片 網頁元素，用來顯示資料。
    const card = document.createElement("article");
    // 執行這一步操作或提供參數：card.className = "panel booking-item";。
    card.className = "panel booking-item";
    // 建立 st 變數，存放 STATUS_BADGE[b.status] || { label: b.status, cls: "st-occupied" }。
    const st = STATUS_BADGE[b.status] || { label: b.status, cls: "st-occupied" };

    // 新建 head 網頁元素，用來顯示資料。
    const head = document.createElement("div");
    // 執行這一步操作或提供參數：head.className = "d-flex justify-content-between align-items-center flex-wrap gap-2";。
    head.className = "d-flex justify-content-between align-items-center flex-wrap gap-2";
    // 新建 title 網頁元素，用來顯示資料。
    const title = document.createElement("h3");
    // 將文字顯示在 title，不當成 HTML 執行。
    title.textContent = `#${b.reservation_id} · ${b.type_name}（${b.floor} · ${b.room_number} 號房）`;
    // 新建 badge 網頁元素，用來顯示資料。
    const badge = document.createElement("span");
    // 執行這一步操作或提供參數：badge.className = `legend-item ${st.cls}`;。
    badge.className = `legend-item ${st.cls}`;
    // 將文字顯示在 badge，不當成 HTML 執行。
    badge.textContent = st.label;
    // 將元素加入畫面，顯示前面整理的資料。
    head.append(title, badge);

    // 新建 meta 網頁元素，用來顯示資料。
    const meta = document.createElement("p");
    // 執行這一步操作或提供參數：meta.className = "mt-2 mb-2";。
    meta.className = "mt-2 mb-2";
    // 將文字顯示在 meta，不當成 HTML 執行。
    meta.textContent = `入住 ${b.check_in} → 退房 ${b.check_out}（${b.nights} 晚 · ${b.guest_count} 人）｜ 總額 NT$ ${Number(b.total_price).toLocaleString("zh-TW")}`;

    // 新建 actions 網頁元素，用來顯示資料。
    const actions = document.createElement("div");
    // 執行這一步操作或提供參數：actions.className = "d-flex flex-wrap gap-2 mt-2";。
    actions.className = "d-flex flex-wrap gap-2 mt-2";

    // 取消操作前先確認使用者意圖。
    if (b.can_cancel) {
      // 新建 cancelBtn 網頁元素，用來顯示資料。
      const cancelBtn = document.createElement("button");
      // 執行這一步操作或提供參數：cancelBtn.type = "button";。
      cancelBtn.type = "button";
      // 執行這一步操作或提供參數：cancelBtn.className = "btn-outline-danger px-3";。
      cancelBtn.className = "btn-outline-danger px-3";
      // 將文字顯示在 cancelBtn，不當成 HTML 執行。
      cancelBtn.textContent = "取消訂房（釋放房間）";
      // 綁定網頁事件，使用者操作時執行這段程式。
      cancelBtn.onclick = async () => {
        // 先判斷 (!confirm(`確定取消訂房 #${b.reservation_id}（${b.floor} · ${b.room_number} 號房）？取消後房間將立即釋放。`…，符合條件才執行。
        if (!confirm(`確定取消訂房 #${b.reservation_id}（${b.floor} · ${b.room_number} 號房）？取消後房間將立即釋放。`)) return;
        // 控制按鈕／欄位是否停用，避免操作期間重複送出。
        cancelBtn.disabled = true;
        // 嘗試執行可能失敗的操作。
        try {
          // 向後端送出取消請求，由後端判斷是否有資格。
          const r = await fetch(`/api/reservations/${b.reservation_id}/cancel`, {
            // 指定 HTTP 請求的方法：method: "POST",。
            method: "POST",
            // 設定請求標頭，例如 JSON 格式與 CSRF 權杖。
            headers: { "Content-Type": "application/json", "X-CSRF-Token": form.dataset.csrf },
            // 將資料轉成 JSON 字串，供後端解析。
            body: JSON.stringify(lastCreds),
          });
          // 把 HTTP 回應解析為 JSON，供網頁使用。
          const body = await r.json();
          // 將文字顯示在 msgEl，不當成 HTML 執行。
          msgEl.textContent = body.message || "處理完成。";
          // 先判斷 (r.ok) await executeLookup();，符合條件才執行。
          if (r.ok) await executeLookup();
        // 捕捉錯誤，讓網頁可以顯示失敗原因。
        } catch {
          // 將文字顯示在 msgEl，不當成 HTML 執行。
          msgEl.textContent = "連線失敗，請稍後再試。";
        // 無論成功或失敗，都執行最後的狀態清理。
        } finally {
          // 控制按鈕／欄位是否停用，避免操作期間重複送出。
          cancelBtn.disabled = false;
        }
      };
      // 將元素加入畫面，顯示前面整理的資料。
      actions.append(cancelBtn);
    }

    // 刪除是另外一個 API，不等於取消。
    if (b.can_delete) {
      // 新建 delBtn 網頁元素，用來顯示資料。
      const delBtn = document.createElement("button");
      // 執行這一步操作或提供參數：delBtn.type = "button";。
      delBtn.type = "button";
      // 執行這一步操作或提供參數：delBtn.className = "all-reviews px-2";。
      delBtn.className = "all-reviews px-2";
      // 將文字顯示在 delBtn，不當成 HTML 執行。
      delBtn.textContent = "永久刪除此已取消紀錄";
      // 綁定網頁事件，使用者操作時執行這段程式。
      delBtn.onclick = async () => {
        // 先判斷 (!confirm(`確定永久刪除已取消紀錄 #${b.reservation_id}？此操作不可復原。`)) return;，符合條件才執行。
        if (!confirm(`確定永久刪除已取消紀錄 #${b.reservation_id}？此操作不可復原。`)) return;
        // 控制按鈕／欄位是否停用，避免操作期間重複送出。
        delBtn.disabled = true;
        // 嘗試執行可能失敗的操作。
        try {
          // 呼叫刪除 API，再更新畫面。
          const r = await fetch(`/api/reservations/${b.reservation_id}`, {
            // 指定 HTTP 請求的方法：method: "DELETE",。
            method: "DELETE",
            // 設定請求標頭，例如 JSON 格式與 CSRF 權杖。
            headers: { "Content-Type": "application/json", "X-CSRF-Token": form.dataset.csrf },
            // 將資料轉成 JSON 字串，供後端解析。
            body: JSON.stringify(lastCreds),
          });
          // 把 HTTP 回應解析為 JSON，供網頁使用。
          const body = await r.json();
          // 將文字顯示在 msgEl，不當成 HTML 執行。
          msgEl.textContent = body.message || "已刪除。";
          // 先判斷 (r.ok) await executeLookup();，符合條件才執行。
          if (r.ok) await executeLookup();
        // 捕捉錯誤，讓網頁可以顯示失敗原因。
        } catch {
          // 將文字顯示在 msgEl，不當成 HTML 執行。
          msgEl.textContent = "連線失敗，請稍後再試。";
        // 無論成功或失敗，都執行最後的狀態清理。
        } finally {
          // 控制按鈕／欄位是否停用，避免操作期間重複送出。
          delBtn.disabled = false;
        }
      };
      // 將元素加入畫面，顯示前面整理的資料。
      actions.append(delBtn);
    }

    // 提供符合資格的住宿評價入口。
    if (b.can_review) {
      // 新建 revLink 網頁元素，用來顯示資料。
      const revLink = document.createElement("a");
      // 執行這一步操作或提供參數：revLink.className = "btn px-3";。
      revLink.className = "btn px-3";
      // 設定使用者點擊後前往的連結。
      revLink.href = "/reviews#review-box";
      // 將文字顯示在 revLink，不當成 HTML 執行。
      revLink.textContent = "前往評價此住宿 →";
      // 將元素加入畫面，顯示前面整理的資料。
      actions.append(revLink);
    // 前面的條件不成立時繼續判斷：} else if (b.already_reviewed) {。
    } else if (b.already_reviewed) {
      // 新建 done 網頁元素，用來顯示資料。
      const done = document.createElement("span");
      // 執行這一步操作或提供參數：done.className = "muted-note align-self-center";。
      done.className = "muted-note align-self-center";
      // 將文字顯示在 done，不當成 HTML 執行。
      done.textContent = "已完成評價 ✓";
      // 將元素加入畫面，顯示前面整理的資料。
      actions.append(done);
    }

    // 將元素加入畫面，顯示前面整理的資料。
    card.append(head, meta, actions);
    // 將元素加入畫面，顯示前面整理的資料。
    grid.append(card);
  }
  // 將元素加入畫面，顯示前面整理的資料。
  resultEl.append(grid);
}

// 依目前輸入的身分資料向後端查詢。
async function executeLookup() {
  // 將文字顯示在 msgEl，不當成 HTML 執行。
  msgEl.textContent = "查詢中…";
  // 嘗試執行可能失敗的操作。
  try {
    // 向後端 API 發送 HTTP 請求，取得 res。
    const res = await fetch("/api/my-bookings/lookup", {
      // 指定 HTTP 請求的方法：method: "POST",。
      method: "POST",
      // 設定請求標頭，例如 JSON 格式與 CSRF 權杖。
      headers: { "Content-Type": "application/json", "X-CSRF-Token": form.dataset.csrf },
      // 將資料轉成 JSON 字串，供後端解析。
      body: JSON.stringify(lastCreds),
    });
    // 把 HTTP 回應解析為 JSON，供網頁使用。
    const body = await res.json();
    // 先判斷 (!res.ok) {，符合條件才執行。
    if (!res.ok) {
      // 更新 HTML 容器的內容：resultEl.innerHTML = "";。
      resultEl.innerHTML = "";
      // 將文字顯示在 msgEl，不當成 HTML 執行。
      msgEl.textContent = body.message || "查無符合條件的訂房紀錄。";
      // 回傳結果或提早結束目前的函式：return;。
      return;
    }
    // 將文字顯示在 msgEl，不當成 HTML 執行。
    msgEl.textContent = `共找到 ${body.bookings.length} 筆訂房紀錄。`;
    // 執行這一步操作或提供參數：renderBookings(body.bookings);。
    renderBookings(body.bookings);
  // 捕捉錯誤，讓網頁可以顯示失敗原因。
  } catch {
    // 將文字顯示在 msgEl，不當成 HTML 執行。
    msgEl.textContent = "連線失敗，請稍後再試。";
  }
}

// 處理查詢表單送出事件。
form.addEventListener("submit", async e => {
  // 取消表單原本的送出行為，改由 JavaScript 呼叫 API。
  e.preventDefault();
  // 設定表單欄位的值：lastCreds = { phone: form.elements.phone.value.trim() };。
  lastCreds = { phone: form.elements.phone.value.trim() };
  // 先判斷 (activeMode === "email") {，符合條件才執行。
  if (activeMode === "email") {
    // 設定表單欄位的值：lastCreds.email = form.elements.email.value.trim();。
    lastCreds.email = form.elements.email.value.trim();
  // 處理前面條件不成立的情況。
  } else {
    // 設定表單欄位的值：lastCreds.reservation_id = form.elements.reservation_id.value.trim();。
    lastCreds.reservation_id = form.elements.reservation_id.value.trim();
  }
  // 執行這一步操作或提供參數：await executeLookup();。
  await executeLookup();
});
