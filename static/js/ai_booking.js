// 取得 AI 訂房頁會用到的 DOM 元素。
const form = document.querySelector("#ai-recommend");
// 建立 表單欄位 變數，存放 form.elements。
const fields = form.elements;
// 從網頁取得 送出按鈕 元素，後面可讀取或更新它。
const submit = form.querySelector("[type=submit]");
// 從網頁取得 目前模式 元素，後面可讀取或更新它。
const mode = document.querySelector("#mode");
// 從網頁取得 提示區 元素，後面可讀取或更新它。
const notice = document.querySelector("#notice");
// 從網頁取得 selection 元素，後面可讀取或更新它。
const selection = document.querySelector("#selection");
// 從網頁取得 結果清單 元素，後面可讀取或更新它。
const list = document.querySelector("#list");

// 取得推薦結果中的直接訂房表單。
const directPanel = document.querySelector("#direct-book-panel");
// 從網頁取得 directTitle 元素，後面可讀取或更新它。
const directTitle = document.querySelector("#direct-title");
// 從網頁取得 directSummary 元素，後面可讀取或更新它。
const directSummary = document.querySelector("#direct-summary");
// 從網頁取得 直接訂房表單 元素，後面可讀取或更新它。
const directForm = document.querySelector("#direct-guest-form");
// 從網頁取得 直接訂房錯誤區 元素，後面可讀取或更新它。
const directError = document.querySelector("#direct-error");
// 從網頁取得 直接訂房按鈕 元素，後面可讀取或更新它。
const directSubmit = document.querySelector("#direct-submit");
// 從網頁取得 closeDirect 元素，後面可讀取或更新它。
const closeDirect = document.querySelector("#close-direct");

// 設定訂單成功後的顯示區。
const receipt = document.querySelector("#direct-receipt");
// 從網頁取得 receiptDl 元素，後面可讀取或更新它。
const receiptDl = document.querySelector("#receipt-dl");
// 從網頁取得 cancelOrderBtn 元素，後面可讀取或更新它。
const cancelOrderBtn = document.querySelector("#cancel-direct-order");
// 從網頁取得 receiptMsg 元素，後面可讀取或更新它。
const receiptMsg = document.querySelector("#receipt-msg");

// 建立 目前訂單 ID 變數，存放 null。
let currentReservationId = null;

// 用瀏覽器的安全亂數建立每次送單的識別鍵。
function randomHex32() {
  // 建立 bytes 變數，存放 new Uint8Array(16)。
  const bytes = new Uint8Array(16);
  // 執行這一步操作或提供參數：crypto.getRandomValues(bytes);。
  crypto.getRandomValues(bytes);
  // 回傳結果或提早結束目前的函式：return Array.from(bytes, b => b.toString(16).padStart(2, "0")).join("");。
  return Array.from(bytes, b => b.toString(16).padStart(2, "0")).join("");
}

// 執行這一步操作或提供參數：initDates(fields);。
initDates(fields);

// 提供常見需求範例，讓使用者快速試用。
for (const button of form.querySelectorAll(".examples button")) {
  // 綁定網頁事件，使用者操作時執行這段程式。
  button.onclick = () => {
    // 建立 sample 變數，存放 button.textContent.trim()。
    const sample = button.textContent.trim();
    // 設定表單欄位的值：fields.text.value = sample;。
    fields.text.value = sample;
    // 先判斷 (sample.includes("兩晚") && fields.check_in.value) {，符合條件才執行。
    if (sample.includes("兩晚") && fields.check_in.value) {
      // 建立 end 變數，存放 new Date(fields.check_in.value + "T00:00:00Z")。
      const end = new Date(fields.check_in.value + "T00:00:00Z");
      // 執行這一步操作或提供參數：end.setUTCDate(end.getUTCDate() + 2);。
      end.setUTCDate(end.getUTCDate() + 2);
      // 設定表單欄位的值：fields.check_out.value = end.toISOString().slice(0, 10);。
      fields.check_out.value = end.toISOString().slice(0, 10);
    }
    // 先判斷 (sample.includes("一人")) fields.guests.value = 1;，符合條件才執行。
    if (sample.includes("一人")) fields.guests.value = 1;
    // 前面的條件不成立時繼續判斷：else if (sample.includes("兩人") || sample.includes("兩個")) fields.guests.value = 2;。
    else if (sample.includes("兩人") || sample.includes("兩個")) fields.guests.value = 2;
    // 前面的條件不成立時繼續判斷：else if (sample.includes("四人") || sample.includes("四個")) fields.guests.value = 4;。
    else if (sample.includes("四人") || sample.includes("四個")) fields.guests.value = 4;
    // 執行這一步操作或提供參數：fields.text.focus();。
    fields.text.focus();
  };
}

// 綁定網頁事件，使用者操作時執行這段程式。
closeDirect.onclick = () => {
  // 控制 直接訂房區 是否隱藏。
  directPanel.hidden = true;
  // 將文字顯示在 直接訂房錯誤區，不當成 HTML 執行。
  directError.textContent = "";
};

// 從推薦卡片開啟直接預訂視窗，帶入已知的房型資料。
function openDirectBooking(room, checkIn, checkOut, guests) {
  // 控制 訂房收據 是否隱藏。
  receipt.hidden = true;
  // 將文字顯示在 receiptMsg，不當成 HTML 執行。
  receiptMsg.textContent = "";
  // 將文字顯示在 直接訂房錯誤區，不當成 HTML 執行。
  directError.textContent = "";
  // 設定表單欄位的值：directForm.elements.type_id.value = room.type_id;。
  directForm.elements.type_id.value = room.type_id;
  // 設定表單欄位的值：directForm.elements.check_in.value = checkIn;。
  directForm.elements.check_in.value = checkIn;
  // 設定表單欄位的值：directForm.elements.check_out.value = checkOut;。
  directForm.elements.check_out.value = checkOut;
  // 設定表單欄位的值：directForm.elements.guests.value = guests;。
  directForm.elements.guests.value = guests;
  // 執行這一步操作或提供參數：directForm.dataset.idempotencyKey = randomHex32();。
  directForm.dataset.idempotencyKey = randomHex32();
  // 將文字顯示在 directTitle，不當成 HTML 執行。
  directTitle.textContent = `直接訂房：${room.type_name}`;
  // 將文字顯示在 directSummary，不當成 HTML 執行。
  directSummary.textContent = `${checkIn} 至 ${checkOut}（${room.nights} 晚）· ${guests} 人 · 預估總額 ${money(room.total_price)} · 目前可訂 ${room.available_count} 間`;
  // 控制 直接訂房區 是否隱藏。
  directPanel.hidden = false;
  // 控制按鈕／欄位是否停用，避免操作期間重複送出。
  directSubmit.disabled = false;
  // 將畫面捲動至目前操作的區域。
  directPanel.scrollIntoView({ behavior: "smooth", block: "start" });
}

// 攔截表單送出，改用非同步 API 查詢。
form.addEventListener("submit", async event => {
  // 取消表單原本的送出行為，改由 JavaScript 呼叫 API。
  event.preventDefault();
  // 更新 HTML 容器的內容：list.innerHTML = "";。
  list.innerHTML = "";
  // 將文字顯示在 selection，不當成 HTML 執行。
  selection.textContent = "";
  // 控制 直接訂房區 是否隱藏。
  directPanel.hidden = true;
  // 將文字顯示在 目前模式，不當成 HTML 執行。
  mode.textContent = "正在搜尋最適合您的空房…";
  // 修改元素 CSS 類別，讓畫面顯示對應狀態。
  mode.classList.remove("rejected-title");
  // 修改元素 CSS 類別，讓畫面顯示對應狀態。
  notice.classList.remove("rejected-box");
  // 將文字顯示在 提示區，不當成 HTML 執行。
  notice.textContent = "正在為您比對空房與房型特色…";
  // 控制按鈕／欄位是否停用，避免操作期間重複送出。
  submit.disabled = true;

  // 收集使用者文字、日期及人數，不自行判斷全部需求。
  const input = {
    // 提供 入住日 欄位： fields.check_in.value,。
    check_in: fields.check_in.value,
    // 提供 退房日 欄位： fields.check_out.value,。
    check_out: fields.check_out.value,
    // 提供 入住人數 欄位： fields.guests.value,。
    guests: fields.guests.value,
    // 提供 文字內容 欄位： fields.text.value.trim(),。
    text: fields.text.value.trim(),
  };

  // 嘗試執行可能失敗的操作。
  try {
    // 把資料送到 Flask 推薦 API，由後端解析及查房。
    const response = await fetch("/api/recommend", {
      // 指定 HTTP 請求的方法：method: "POST",。
      method: "POST",
      // 設定請求標頭，例如 JSON 格式與 CSRF 權杖。
      headers: { "Content-Type": "application/json", "X-CSRF-Token": form.dataset.csrf },
      // 將資料轉成 JSON 字串，供後端解析。
      body: JSON.stringify(input),
      // 設定逾時／取消訊號，避免請求一直等待。
      signal: AbortSignal.timeout(35000),
    });
    // 分析 HTTP 回應，顯示後端的錯誤資訊。
    const result = await response.json();
    // 先判斷 (!response.ok) {，符合條件才執行。
    if (!response.ok) {
      // 先判斷 (result.status === "rejected_off_topic") {，符合條件才執行。
      if (result.status === "rejected_off_topic") {
        // 將文字顯示在 目前模式，不當成 HTML 執行。
        mode.textContent = "此問題超出訂房服務範圍";
        // 修改元素 CSS 類別，讓畫面顯示對應狀態。
        mode.classList.add("rejected-title");
        // 修改元素 CSS 類別，讓畫面顯示對應狀態。
        notice.classList.add("rejected-box");
      // 處理前面條件不成立的情況。
      } else {
        // 將文字顯示在 目前模式，不當成 HTML 執行。
        mode.textContent = "請調整查詢內容";
      }
      // 將文字顯示在 提示區，不當成 HTML 執行。
      notice.textContent = result.message || "查詢未完成。";
      // 回傳結果或提早結束目前的函式：return;。
      return;
    }

    // 將文字顯示在 目前模式，不當成 HTML 執行。
    mode.textContent = result.mode;
    // 將文字顯示在 提示區，不當成 HTML 執行。
    notice.textContent = result.message;
    // 更新後端實際採用的日期。
    const c = result.conditions;
    // 建立 resolvedCheckIn 變數，存放 c.check_in || input.check_in。
    const resolvedCheckIn = c.check_in || input.check_in;
    // 建立 resolvedCheckOut 變數，存放 c.check_out || input.check_out。
    const resolvedCheckOut = c.check_out || input.check_out;
    // 設定表單欄位的值：fields.check_in.value = resolvedCheckIn;。
    fields.check_in.value = resolvedCheckIn;
    // 設定表單欄位的值：fields.check_out.value = resolvedCheckOut;。
    fields.check_out.value = resolvedCheckOut;
    // 設定表單欄位的值：fields.guests.value = c.guests;。
    fields.guests.value = c.guests;
    // 顯示推薦結果及摘要。
    const summary = [resolvedCheckIn + " 至 " + resolvedCheckOut, c.nights + " 晚", c.guests + " 人"];
    // 先判斷 (c.nightly_budget !== null) summary.push("每晚上限 " + money(c.nightly_budget));，符合條件才執行。
    if (c.nightly_budget !== null) summary.push("每晚上限 " + money(c.nightly_budget));
    // 先判斷 (c.total_budget !== null) summary.push("總預算 " + money(c.total_budget));，符合條件才執行。
    if (c.total_budget !== null) summary.push("總預算 " + money(c.total_budget));
    // 先判斷 (c.strict_budget_matched === false) summary.push("已推薦最接近替代房型");，符合條件才執行。
    if (c.strict_budget_matched === false) summary.push("已推薦最接近替代房型");
    // 執行這一步操作或提供參數：summary.push(...(c.preferences || []));。
    summary.push(...(c.preferences || []));
    // 將文字顯示在 selection，不當成 HTML 執行。
    selection.textContent = summary.join(" · ");

    // 將每個候選房型建立成卡片。
    for (const room of result.rooms) {
      // 新建 卡片 網頁元素，用來顯示資料。
      const card = document.createElement("article");
      // 建立 圖片 變數，存放 new Image()。
      const img = new Image();
      // 設定要載入的圖片路徑。
      img.src = "/static/images/" + (photos.get(room.type_name) ?? 0) + ".jpg";
      // 設定圖片替代文字，無法顯示圖片時仍可了解內容。
      img.alt = room.type_name + "空間示意";

      // 新建 info 網頁元素，用來顯示資料。
      const info = element("div", "", "info");
      // 新建 該筆資料 網頁元素，用來顯示資料。
      const row = element("div", "", "d-flex justify-content-between align-items-center flex-wrap gap-2");
      // 將元素加入畫面，顯示前面整理的資料。
      row.append(element("h3", room.type_name), element("span", `${room.floor_range || ""} · 最多 ${room.capacity} 人`, "capacity"));
      // 建立 星級評分 變數，存放 room.review_count。
      const rating = room.review_count
        // 執行這一步操作或提供參數：? `★ ${Number(room.average_rating).toFixed(1)} ／ 5 · ${room.review_count} 則評價`。
        ? `★ ${Number(room.average_rating).toFixed(1)} ／ 5 · ${room.review_count} 則評價`
        // 執行這一步操作或提供參數：: "尚無評價";。
        : "尚無評價";
      // 新建 price 網頁元素，用來顯示資料。
      const price = element("div", "", "price");
      // 將元素加入畫面，顯示前面整理的資料。
      price.append(element("strong", money(room.base_price)), " ／ 晚");
      // 新建 total 網頁元素，用來顯示資料。
      const total = element("div", `${room.nights} 晚預估 ${money(room.total_price)} · 可訂 ${room.available_count} 間`, "total");

      // 新建 btnRow 網頁元素，用來顯示資料。
      const btnRow = element("div", "", "d-flex gap-2");
      // 推薦房型仍需走正式訂房流程。
      const directBtn = element("button", "直接在此訂房", "btn flex-grow-1");
      // 執行這一步操作或提供參數：directBtn.type = "button";。
      directBtn.type = "button";
      // 綁定網頁事件，使用者操作時執行這段程式。
      directBtn.onclick = () => openDirectBooking(room, resolvedCheckIn, resolvedCheckOut, c.guests);
      // 由房型 ID 開啟詳細頁。
      const detailLink = element("a", "詳細介紹", "btn-outline-pine text-center");
      // 設定使用者點擊後前往的連結。
      detailLink.href = `/rooms/${room.type_id}`;
      // 將元素加入畫面，顯示前面整理的資料。
      btnRow.append(directBtn, detailLink);

      // 將元素加入畫面，顯示前面整理的資料。
      info.append(
        // 執行這一步操作或提供參數：row,。
        row,
        // 執行這一步操作或提供參數：element("p", room.window_view ? `窗戶採光：${room.window_view}` : (room.description ?? "")…。
        element("p", room.window_view ? `窗戶採光：${room.window_view}` : (room.description ?? ""), "spec-line"),
        // 執行這一步操作或提供參數：element("strong", rating, "score"),。
        element("strong", rating, "score"),
        // 執行這一步操作或提供參數：element("p", room.reason, "why"),。
        element("p", room.reason, "why"),
        // 執行這一步操作或提供參數：price,。
        price,
        // 執行這一步操作或提供參數：total,。
        total,
        // 執行這一步操作或提供參數：btnRow,。
        btnRow,
      );
      // 將元素加入畫面，顯示前面整理的資料。
      card.append(img, info);
      // 將元素加入畫面，顯示前面整理的資料。
      list.append(card);
    }

    // 沒有房間時顯示適當的提示。
    if (!result.rooms.length) notice.textContent += " 查無符合條件的空房，請調整日期。";
    // 將畫面捲動至目前操作的區域。
    mode.scrollIntoView({ block: "nearest" });
  // 捕捉錯誤，讓網頁可以顯示失敗原因。
  } catch {
    // 將文字顯示在 目前模式，不當成 HTML 執行。
    mode.textContent = "暫時無法推薦";
    // 將文字顯示在 提示區，不當成 HTML 執行。
    notice.textContent = "查詢未完成，請稍後重試。";
  // 無論成功或失敗，都執行最後的狀態清理。
  } finally {
    // 控制按鈕／欄位是否停用，避免操作期間重複送出。
    submit.disabled = false;
  }
});

// 先在前端檢查姓名格式，後端仍要重新驗證。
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

// 從 AI 頁直接送出正式訂單。
directForm.addEventListener("submit", async event => {
  // 取消表單原本的送出行為，改由 JavaScript 呼叫 API。
  event.preventDefault();
  // 將文字顯示在 直接訂房錯誤區，不當成 HTML 執行。
  directError.textContent = "";
  // 建立 lnErr 變數，存放 validateGuestName(directForm.elements.last_name.value, "姓氏")。
  const lnErr = validateGuestName(directForm.elements.last_name.value, "姓氏");
  // 建立 fnErr 變數，存放 validateGuestName(directForm.elements.first_name.value, "名字")。
  const fnErr = validateGuestName(directForm.elements.first_name.value, "名字");
  // 先判斷 (lnErr || fnErr) {，符合條件才執行。
  if (lnErr || fnErr) {
    // 將文字顯示在 直接訂房錯誤區，不當成 HTML 執行。
    directError.textContent = lnErr || fnErr;
    // 回傳結果或提早結束目前的函式：return;。
    return;
  }
  // 控制按鈕／欄位是否停用，避免操作期間重複送出。
  directSubmit.disabled = true;
  // 將文字顯示在 直接訂房按鈕，不當成 HTML 執行。
  directSubmit.textContent = "正在為您保留房間…";

  // 整理訂房 API 需要的欄位。
  const payload = {
    // 提供 房型 ID 欄位： directForm.elements.type_id.value,。
    type_id: directForm.elements.type_id.value,
    // 提供 入住日 欄位： directForm.elements.check_in.value,。
    check_in: directForm.elements.check_in.value,
    // 提供 退房日 欄位： directForm.elements.check_out.value,。
    check_out: directForm.elements.check_out.value,
    // 提供 入住人數 欄位： directForm.elements.guests.value,。
    guests: directForm.elements.guests.value,
    // 提供 姓氏 欄位： directForm.elements.last_name.value.trim(),。
    last_name: directForm.elements.last_name.value.trim(),
    // 提供 名字 欄位： directForm.elements.first_name.value.trim(),。
    first_name: directForm.elements.first_name.value.trim(),
    // 提供 電子郵件 欄位： directForm.elements.email.value.trim(),。
    email: directForm.elements.email.value.trim(),
    // 提供 電話 欄位： directForm.elements.phone.value.trim(),。
    phone: directForm.elements.phone.value.trim(),
  };

  // 嘗試執行可能失敗的操作。
  try {
    // 送出 CSRF Token 與冪等鍵，避免偽造或重複提交。
    const response = await fetch("/api/reservations", {
      // 指定 HTTP 請求的方法：method: "POST",。
      method: "POST",
      // 設定請求標頭，例如 JSON 格式與 CSRF 權杖。
      headers: {
        // 執行這一步操作或提供參數："Content-Type": "application/json",。
        "Content-Type": "application/json",
        // 執行這一步操作或提供參數："X-CSRF-Token": form.dataset.csrf,。
        "X-CSRF-Token": form.dataset.csrf,
        // 執行這一步操作或提供參數："Idempotency-Key": directForm.dataset.idempotencyKey,。
        "Idempotency-Key": directForm.dataset.idempotencyKey,
      },
      // 將資料轉成 JSON 字串，供後端解析。
      body: JSON.stringify(payload),
    });
    // 後端拒絕時顯示原因，不虛構成功結果。
    const body = await response.json();
    // 先判斷 (!response.ok) {，符合條件才執行。
    if (!response.ok) {
      // 將文字顯示在 直接訂房錯誤區，不當成 HTML 執行。
      directError.textContent = body.message || "訂房失敗，請檢查欄位後再試。";
      // 先判斷 (response.status === 400) directForm.dataset.idempotencyKey = randomHex32();，符合條件才執行。
      if (response.status === 400) directForm.dataset.idempotencyKey = randomHex32();
      // 回傳結果或提早結束目前的函式：return;。
      return;
    }

    // 執行這一步操作或提供參數：currentReservationId = body.reservation_id;。
    currentReservationId = body.reservation_id;
    // 控制 直接訂房區 是否隱藏。
    directPanel.hidden = true;
    // 更新 HTML 容器的內容：receiptDl.innerHTML = "";。
    receiptDl.innerHTML = "";
    // 只有成功回應才顯示正式訂單資訊。
    const pairs = [
      // 執行這一步操作或提供參數：["訂房編號", body.reservation_id],。
      ["訂房編號", body.reservation_id],
      // 執行這一步操作或提供參數：["入住樓層／房號", `${body.type_name} · ${body.floor} · ${body.room_number} 號房`],。
      ["入住樓層／房號", `${body.type_name} · ${body.floor} · ${body.room_number} 號房`],
      // 執行這一步操作或提供參數：["入住／退房", `${body.check_in} 至 ${body.check_out}（${body.nights} 晚）`],。
      ["入住／退房", `${body.check_in} 至 ${body.check_out}（${body.nights} 晚）`],
      // 執行這一步操作或提供參數：["住宿總金額", money(body.total_price)],。
      ["住宿總金額", money(body.total_price)],
      // 執行這一步操作或提供參數：["訂單狀態", `${body.status}（現場付款預約制）`],。
      ["訂單狀態", `${body.status}（現場付款預約制）`],
    ];
    // 逐一處理符合迴圈條件的資料：for (const [k, v] of pairs) receiptDl.append(element("dt", k), element("dd", String(v…。
    for (const [k, v] of pairs) receiptDl.append(element("dt", k), element("dd", String(v)));
    // 控制 cancelOrderBtn 是否隱藏。
    cancelOrderBtn.hidden = false;
    // 控制按鈕／欄位是否停用，避免操作期間重複送出。
    cancelOrderBtn.disabled = false;
    // 將文字顯示在 receiptMsg，不當成 HTML 執行。
    receiptMsg.textContent = "";
    // 控制 訂房收據 是否隱藏。
    receipt.hidden = false;
    // 將畫面捲動至目前操作的區域。
    receipt.scrollIntoView({ behavior: "smooth", block: "start" });
  // 捕捉錯誤，讓網頁可以顯示失敗原因。
  } catch {
    // 將文字顯示在 直接訂房錯誤區，不當成 HTML 執行。
    directError.textContent = "連線中斷，請先至「我的訂房」確認是否已成立。";
  // 無論成功或失敗，都執行最後的狀態清理。
  } finally {
    // 控制按鈕／欄位是否停用，避免操作期間重複送出。
    directSubmit.disabled = false;
    // 將文字顯示在 直接訂房按鈕，不當成 HTML 執行。
    directSubmit.textContent = "確認立即訂房（現場付款預約制）";
  }
});

// 取消訂單也是透過後端 API 執行。
cancelOrderBtn.addEventListener("click", async () => {
  // 先判斷 (!currentReservationId || cancelOrderBtn.disabled) return;，符合條件才執行。
  if (!currentReservationId || cancelOrderBtn.disabled) return;
  // 先判斷 (!confirm("確定取消此筆訂房？房間將立即釋放。")) return;，符合條件才執行。
  if (!confirm("確定取消此筆訂房？房間將立即釋放。")) return;
  // 控制按鈕／欄位是否停用，避免操作期間重複送出。
  cancelOrderBtn.disabled = true;
  // 嘗試執行可能失敗的操作。
  try {
    // 向後端 API 發送 HTTP 請求，取得 res。
    const res = await fetch(`/api/reservations/${currentReservationId}/cancel`, {
      // 指定 HTTP 請求的方法：method: "POST",。
      method: "POST",
      // 設定請求標頭，例如 JSON 格式與 CSRF 權杖。
      headers: { "Content-Type": "application/json", "X-CSRF-Token": form.dataset.csrf },
      // 將資料轉成 JSON 字串，供後端解析。
      body: JSON.stringify({}),
    });
    // 把 HTTP 回應解析為 JSON，供網頁使用。
    const body = await res.json();
    // 將文字顯示在 receiptMsg，不當成 HTML 執行。
    receiptMsg.textContent = body.message || "處理完成。";
    // 先判斷 (res.ok) {，符合條件才執行。
    if (res.ok) {
      // 控制 cancelOrderBtn 是否隱藏。
      cancelOrderBtn.hidden = true;
      // 執行這一步操作或提供參數：currentReservationId = null;。
      currentReservationId = null;
      // 回傳結果或提早結束目前的函式：return;。
      return;
    }
  // 捕捉錯誤，讓網頁可以顯示失敗原因。
  } catch {
    // 將文字顯示在 receiptMsg，不當成 HTML 執行。
    receiptMsg.textContent = "無法連線至伺服器。";
  }
  // 控制按鈕／欄位是否停用，避免操作期間重複送出。
  cancelOrderBtn.disabled = false;
});
