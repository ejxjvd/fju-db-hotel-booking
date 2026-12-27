// 取得評價頁所需的表單和顯示區。
const box = document.querySelector("#review-box");
// 建立 CSRF 防偽碼 變數，存放 box.dataset.csrf。
const csrf = box.dataset.csrf;
// 從網頁取得 lookupForm 元素，後面可讀取或更新它。
const lookupForm = document.querySelector("#rev-lookup-form");
// 從網頁取得 picker 元素，後面可讀取或更新它。
const picker = document.querySelector("#stay-picker");
// 從網頁取得 submitForm 元素，後面可讀取或更新它。
const submitForm = document.querySelector("#review-form");
// 從網頁取得 authModeInput 元素，後面可讀取或更新它。
const authModeInput = document.querySelector("#auth-mode-input");
// 從網頁取得 directFields 元素，後面可讀取或更新它。
const directFields = document.querySelector("#direct-id-fields");
// 從網頁取得 directPhoneWrap 元素，後面可讀取或更新它。
const directPhoneWrap = document.querySelector("#direct-phone-wrap");
// 從網頁取得 fillDemoBtn 元素，後面可讀取或更新它。
const fillDemoBtn = document.querySelector("#fill-demo-review");
// 從網頁取得 selectedBanner 元素，後面可讀取或更新它。
const selectedBanner = document.querySelector("#selected-stay-banner");
// 從網頁取得 提示訊息 元素，後面可讀取或更新它。
const message = document.querySelector("#feedback-message");
// 從網頁取得 scores 元素，後面可讀取或更新它。
const scores = document.querySelector("#scores");
// 從網頁取得 comments 元素，後面可讀取或更新它。
const comments = document.querySelector("#comments");
// 從網頁取得 title 元素，後面可讀取或更新它。
const title = document.querySelector("#list-title");
// 從網頁取得 tabs 元素，後面可讀取或更新它。
const tabs = document.querySelectorAll(".mode-tab");

// 記錄目前查詢模式及請求狀態。
let currentRequest;
// 建立 selectedStayId 變數，存放 null。
let selectedStayId = null;
// 建立 verifiedCreds 變數，存放 {}。
let verifiedCreds = {};

// 使用 DOM 方式建立文字節點，避免把留言直接當 HTML 執行。
function node(tag, text, cls = "") {
  // 新建 item 網頁元素，用來顯示資料。
  const item = document.createElement(tag);
  // 將文字顯示在 item，不當成 HTML 執行。
  item.textContent = text;
  // 先判斷 (cls) item.className = cls;，符合條件才執行。
  if (cls) item.className = cls;
  // 回傳結果或提早結束目前的函式：return item;。
  return item;
}

// 整理評價平均分數。
function average(row) {
  // 回傳結果或提早結束目前的函式：return row.review_count ? `★ ${row.average_rating.toFixed(1)} ／ 5　·　${row.review_coun…。
  return row.review_count ? `★ ${row.average_rating.toFixed(1)} ／ 5　·　${row.review_count} 則` : "尚無評價";
}

// 執行這一步操作或提供參數：tabs.forEach(tab => {。
tabs.forEach(tab => {
  // 切換評價查詢方式。
  tab.addEventListener("click", () => {
    // 建立 目前模式 變數，存放 tab.dataset.auth。
    const mode = tab.dataset.auth;
    // 設定表單欄位的值：authModeInput.value = mode;。
    authModeInput.value = mode;
    // 修改元素 CSS 類別，讓畫面顯示對應狀態。
    tabs.forEach(t => t.classList.toggle("active", t === tab));
    // 控制 lookupForm 是否隱藏。
    lookupForm.hidden = mode !== "phone_email";
    // 控制 picker 是否隱藏。
    picker.hidden = mode !== "phone_email" || !picker.children.length;
    // 控制 selectedBanner 是否隱藏。
    selectedBanner.hidden = mode !== "phone_email" || !selectedStayId;
    // 控制 directFields 是否隱藏。
    directFields.hidden = mode === "phone_email";
    // 控制 directPhoneWrap 是否隱藏。
    directPhoneWrap.hidden = mode !== "reservation_phone";
    // 執行這一步操作或提供參數：submitForm.elements.reservation_id.required = mode !== "phone_email";。
    submitForm.elements.reservation_id.required = mode !== "phone_email";
    // 執行這一步操作或提供參數：submitForm.elements.direct_phone.required = mode === "reservation_phone";。
    submitForm.elements.direct_phone.required = mode === "reservation_phone";
    // 將文字顯示在 提示訊息，不當成 HTML 執行。
    message.textContent = "";
  });
});

// 初始化頁面展示資料。
fillDemoBtn?.addEventListener("click", () => {
  // 從網頁取得 peTab 元素，後面可讀取或更新它。
  const peTab = document.querySelector('.mode-tab[data-auth="phone_email"]');
  // 先判斷 (peTab) peTab.click();，符合條件才執行。
  if (peTab) peTab.click();
  // 設定表單欄位的值：lookupForm.elements.phone.value = "0900-000-001";。
  lookupForm.elements.phone.value = "0900-000-001";
  // 設定表單欄位的值：lookupForm.elements.email.value = "hb4-01@example.invalid";。
  lookupForm.elements.email.value = "hb4-01@example.invalid";
  // 執行這一步操作或提供參數：lookupForm.requestSubmit();。
  lookupForm.requestSubmit();
});

// 統一呼叫 JSON API 的處理方式。
async function getJSON(url, signal) {
  // 向後端 API 發送 HTTP 請求，取得 HTTP 回應。
  const response = await fetch(url, { signal });
  // 先判斷 (!response.ok) throw new Error();，符合條件才執行。
  if (!response.ok) throw new Error();
  // 回傳結果或提早結束目前的函式：return response.json();。
  return response.json();
}

// 取消上一個尚未完成的查詢，避免舊資料蓋掉新資料。
async function showReviews(type) {
  // 執行這一步操作或提供參數：currentRequest?.abort();。
  currentRequest?.abort();
  // 執行這一步操作或提供參數：currentRequest = new AbortController();。
  currentRequest = new AbortController();
  // 逐一處理符合迴圈條件的資料：for (const button of scores.children) {。
  for (const button of scores.children) {
    // 設定表單欄位的值：button.setAttribute("aria-pressed", String(button.value === String(type?.type_id)));。
    button.setAttribute("aria-pressed", String(button.value === String(type?.type_id)));
  }
  // 將文字顯示在 title，不當成 HTML 執行。
  title.textContent = type ? type.type_name : "所有評論";
  // 將文字顯示在 comments，不當成 HTML 執行。
  comments.textContent = "載入中…";
  // 嘗試執行可能失敗的操作。
  try {
    // 建立 query 變數，存放 type ? "?type_id=" + type.type_id : ""。
    const query = type ? "?type_id=" + type.type_id : "";
    // 建立 查詢資料列 變數，存放 await getJSON("/api/reviews" + query, currentRequest.signal)。
    const rows = await getJSON("/api/reviews" + query, currentRequest.signal);
    // 執行這一步操作或提供參數：comments.replaceChildren(...rows.map(row => {。
    comments.replaceChildren(...rows.map(row => {
      // 新建 article 網頁元素，用來顯示資料。
      const article = document.createElement("article");
      // 新建 stars 網頁元素，用來顯示資料。
      const stars = node("strong", "★".repeat(row.rating));
      // 執行這一步操作或提供參數：stars.setAttribute("aria-label", row.rating + " 顆星");。
      stars.setAttribute("aria-label", row.rating + " 顆星");
      // 將元素加入畫面，顯示前面整理的資料。
      article.append(node("h3", row.type_name), stars, node("p", row.comment ?? ""), node("small", `匿名旅客　·　${row.review_date}`));
      // 回傳結果或提早結束目前的函式：return article;。
      return article;
    }));
    // 先判斷 (!rows.length) comments.textContent = "尚無評價";，符合條件才執行。
    if (!rows.length) comments.textContent = "尚無評價";
  // 捕捉錯誤，讓網頁可以顯示失敗原因。
  } catch (error) {
    // 先判斷 (error.name !== "AbortError") comments.textContent = "暫時無法讀取評論。";，符合條件才執行。
    if (error.name !== "AbortError") comments.textContent = "暫時無法讀取評論。";
  }
}

// 重新讀取最新評價。
async function refresh() {
  // 從網頁取得 overall 元素，後面可讀取或更新它。
  const overall = document.querySelector("#overall");
  // 嘗試執行可能失敗的操作。
  try {
    // 建立 資料 變數，存放 await getJSON("/api/reviews/summary")。
    const data = await getJSON("/api/reviews/summary");
    // 將文字顯示在 overall，不當成 HTML 執行。
    overall.textContent = "整體評分　" + average(data.overall);
    // 執行這一步操作或提供參數：scores.replaceChildren(...data.room_types.map(type => {。
    scores.replaceChildren(...data.room_types.map(type => {
      // 新建 按鈕 網頁元素，用來顯示資料。
      const button = document.createElement("button");
      // 設定表單欄位的值：button.value = type.type_id;。
      button.value = type.type_id;
      // 將元素加入畫面，顯示前面整理的資料。
      button.append(node("strong", type.type_name), node("span", average(type)));
      // 綁定網頁事件，使用者操作時執行這段程式。
      button.onclick = () => showReviews(type);
      // 回傳結果或提早結束目前的函式：return button;。
      return button;
    }));
  // 捕捉錯誤，讓網頁可以顯示失敗原因。
  } catch {
    // 將文字顯示在 overall，不當成 HTML 執行。
    overall.textContent = "暫時無法讀取評分。";
  }
  // 執行這一步操作或提供參數：await showReviews();。
  await showReviews();
}

// 開始查詢可留下評價的訂單。
lookupForm.addEventListener("submit", async e => {
  // 取消表單原本的送出行為，改由 JavaScript 呼叫 API。
  e.preventDefault();
  // 將文字顯示在 提示訊息，不當成 HTML 執行。
  message.textContent = "正在查詢已完成住宿…";
  // 更新 HTML 容器的內容：picker.innerHTML = "";。
  picker.innerHTML = "";
  // 控制 picker 是否隱藏。
  picker.hidden = true;
  // 執行這一步操作或提供參數：selectedStayId = null;。
  selectedStayId = null;
  // 控制 selectedBanner 是否隱藏。
  selectedBanner.hidden = true;

  // 執行這一步操作或提供參數：verifiedCreds = {。
  verifiedCreds = {
    // 提供 電話 欄位： lookupForm.elements.phone.value.trim(),。
    phone: lookupForm.elements.phone.value.trim(),
    // 提供 電子郵件 欄位： lookupForm.elements.email.value.trim(),。
    email: lookupForm.elements.email.value.trim(),
  };

  // 嘗試執行可能失敗的操作。
  try {
    // 透過後端 API 驗證使用者資格。
    const res = await fetch("/api/reviews/lookup", {
      // 指定 HTTP 請求的方法：method: "POST",。
      method: "POST",
      // 設定請求標頭，例如 JSON 格式與 CSRF 權杖。
      headers: { "Content-Type": "application/json", "X-CSRF-Token": csrf },
      // 將資料轉成 JSON 字串，供後端解析。
      body: JSON.stringify(verifiedCreds),
    });
    // 把 HTTP 回應解析為 JSON，供網頁使用。
    const body = await res.json();
    // 先判斷 (!res.ok) {，符合條件才執行。
    if (!res.ok) {
      // 將文字顯示在 提示訊息，不當成 HTML 執行。
      message.textContent = body.message || "查無符合條件的已完成住宿。";
      // 回傳結果或提早結束目前的函式：return;。
      return;
    }

    // 將元素加入畫面，顯示前面整理的資料。
    picker.append(node("p", `共找到 ${body.stays.length} 筆已完成住宿，請點選「待評價」項目：`, "muted-note mb-2"));
    // 整理符合條件的候選訂單。
    let firstAvailable = null;
    // 逐一處理符合迴圈條件的資料：for (const s of body.stays) {。
    for (const s of body.stays) {
      // 新建 item 網頁元素，用來顯示資料。
      const item = document.createElement("button");
      // 執行這一步操作或提供參數：item.type = "button";。
      item.type = "button";
      // 執行這一步操作或提供參數：item.className = "stay-pick-btn" + (s.can_submit ? "" : " disabled");。
      item.className = "stay-pick-btn" + (s.can_submit ? "" : " disabled");
      // 控制按鈕／欄位是否停用，避免操作期間重複送出。
      item.disabled = !s.can_submit;
      // 建立 badge 變數，存放 s.already_reviewed ? `已評價（${s.my_rating}★）` : (s.expired ? "已逾 30 天" : "可評價")。
      const badge = s.already_reviewed ? `已評價（${s.my_rating}★）` : (s.expired ? "已逾 30 天" : "可評價");
      // 將元素加入畫面，顯示前面整理的資料。
      item.append(
        // 執行這一步操作或提供參數：node("strong", `#${s.reservation_id} · ${s.type_name}（${s.floor} · ${s.room_number}）`…。
        node("strong", `#${s.reservation_id} · ${s.type_name}（${s.floor} · ${s.room_number}）`),
        // 執行這一步操作或提供參數：node("span", `${s.check_in} ～ ${s.check_out} · ${badge}`),。
        node("span", `${s.check_in} ～ ${s.check_out} · ${badge}`),
      );
      // 是否能留言要依後端資格判斷。
      if (s.can_submit) {
        // 先判斷 (!firstAvailable) firstAvailable = { btn: item, stay: s };，符合條件才執行。
        if (!firstAvailable) firstAvailable = { btn: item, stay: s };
        // 綁定網頁事件，使用者操作時執行這段程式。
        item.onclick = () => selectStay(item, s);
      }
      // 將元素加入畫面，顯示前面整理的資料。
      picker.append(item);
    }
    // 控制 picker 是否隱藏。
    picker.hidden = false;
    // 先判斷 (firstAvailable) {，符合條件才執行。
    if (firstAvailable) {
      // 執行這一步操作或提供參數：selectStay(firstAvailable.btn, firstAvailable.stay);。
      selectStay(firstAvailable.btn, firstAvailable.stay);
      // 將文字顯示在 提示訊息，不當成 HTML 執行。
      message.textContent = "已自動幫您選取最新一筆待評住宿，填寫星等與評論即可送出！";
    // 處理前面條件不成立的情況。
    } else {
      // 將文字顯示在 提示訊息，不當成 HTML 執行。
      message.textContent = "目前所有已完成住宿皆已評價或已超過 30 天期限。";
    }
  // 捕捉錯誤，讓網頁可以顯示失敗原因。
  } catch {
    // 將文字顯示在 提示訊息，不當成 HTML 執行。
    message.textContent = "連線失敗，請稍後再試。";
  }
});

// 選擇要評價的訂單。
function selectStay(btn, s) {
  // 修改元素 CSS 類別，讓畫面顯示對應狀態。
  picker.querySelectorAll(".stay-pick-btn").forEach(b => b.classList.remove("selected"));
  // 修改元素 CSS 類別，讓畫面顯示對應狀態。
  btn.classList.add("selected");
  // 執行這一步操作或提供參數：selectedStayId = s.reservation_id;。
  selectedStayId = s.reservation_id;
  // 將文字顯示在 selectedBanner，不當成 HTML 執行。
  selectedBanner.textContent = `準備評價：#${s.reservation_id} · ${s.type_name}（${s.floor} · ${s.room_number} 號房，${s.check_in}～${s.check_out}）`;
  // 控制 selectedBanner 是否隱藏。
  selectedBanner.hidden = false;
}

// 綁定網頁事件，使用者操作時執行這段程式。
document.querySelector(".all-reviews").onclick = () => showReviews();

// 處理正式送出評價。
submitForm.addEventListener("submit", async event => {
  // 取消表單原本的送出行為，改由 JavaScript 呼叫 API。
  event.preventDefault();
  // 從網頁取得 按鈕 元素，後面可讀取或更新它。
  const btn = document.querySelector("#review-submit-btn");
  // 先判斷 (btn.disabled) return;，符合條件才執行。
  if (btn.disabled) return;
  // 建立 目前模式 變數，存放 authModeInput.value。
  const mode = authModeInput.value;

  // 整理星數、留言及身分驗證資料。
  const payload = {
    // 提供 auth_mode 欄位： mode,。
    auth_mode: mode,
    // 提供 星級評分 欄位： Number(submitForm.elements.rating.value),。
    rating: Number(submitForm.elements.rating.value),
    // 提供 留言 欄位： submitForm.elements.comment.value.trim(),。
    comment: submitForm.elements.comment.value.trim(),
  };

  // 根據目前選的查詢模式決定身分欄位。
  if (mode === "phone_email") {
    // 先判斷 (!selectedStayId) {，符合條件才執行。
    if (!selectedStayId) {
      // 將文字顯示在 提示訊息，不當成 HTML 執行。
      message.textContent = "請先查詢並點選一筆待評價住宿。";
      // 回傳結果或提早結束目前的函式：return;。
      return;
    }
    // 執行這一步操作或提供參數：payload.reservation_id = selectedStayId;。
    payload.reservation_id = selectedStayId;
    // 執行這一步操作或提供參數：payload.phone = verifiedCreds.phone;。
    payload.phone = verifiedCreds.phone;
    // 執行這一步操作或提供參數：payload.email = verifiedCreds.email;。
    payload.email = verifiedCreds.email;
  // 處理前面條件不成立的情況。
  } else {
    // 設定表單欄位的值：payload.reservation_id = submitForm.elements.reservation_id.value.trim();。
    payload.reservation_id = submitForm.elements.reservation_id.value.trim();
    // 設定表單欄位的值：payload.phone = submitForm.elements.direct_phone.value.trim();。
    payload.phone = submitForm.elements.direct_phone.value.trim();
  }

  // 控制按鈕／欄位是否停用，避免操作期間重複送出。
  btn.disabled = true;
  // 將文字顯示在 提示訊息，不當成 HTML 執行。
  message.textContent = "正在提交…";
  // 嘗試執行可能失敗的操作。
  try {
    // 送往後端，後端會再次檢查住宿與留言資格。
    const response = await fetch("/api/reviews", {
      // 指定 HTTP 請求的方法：method: "POST",。
      method: "POST",
      // 設定請求標頭，例如 JSON 格式與 CSRF 權杖。
      headers: { "Content-Type": "application/json", "X-CSRF-Token": csrf },
      // 將資料轉成 JSON 字串，供後端解析。
      body: JSON.stringify(payload),
    });
    // 把 HTTP 回應解析為 JSON，供網頁使用。
    const result = await response.json();
    // 先判斷 (!response.ok) {，符合條件才執行。
    if (!response.ok) {
      // 將文字顯示在 提示訊息，不當成 HTML 執行。
      message.textContent = result.message || "無法提交評價。";
      // 回傳結果或提早結束目前的函式：return;。
      return;
    }
    // 執行這一步操作或提供參數：submitForm.reset();。
    submitForm.reset();
    // 執行這一步操作或提供參數：selectedStayId = null;。
    selectedStayId = null;
    // 控制 selectedBanner 是否隱藏。
    selectedBanner.hidden = true;
    // 更新 HTML 容器的內容：picker.innerHTML = "";。
    picker.innerHTML = "";
    // 控制 picker 是否隱藏。
    picker.hidden = true;
    // 將文字顯示在 提示訊息，不當成 HTML 執行。
    message.textContent = "評價提交成功，已匿名刊登！";
    // 執行這一步操作或提供參數：await refresh();。
    await refresh();
  // 捕捉錯誤，讓網頁可以顯示失敗原因。
  } catch {
    // 將文字顯示在 提示訊息，不當成 HTML 執行。
    message.textContent = "未收到結果，請重新整理後確認。";
  // 無論成功或失敗，都執行最後的狀態清理。
  } finally {
    // 控制按鈕／欄位是否停用，避免操作期間重複送出。
    btn.disabled = false;
  }
});

// 執行這一步操作或提供參數：refresh();。
refresh();
