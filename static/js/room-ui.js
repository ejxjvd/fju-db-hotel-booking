// 共用房型圖片設定。
const photos = new Map([
  // 執行這一步操作或提供參數：["標準單人房", 1], ["豪華雙人房", 2], ["尊爵雙人房", 3],。
  ["標準單人房", 1], ["豪華雙人房", 2], ["尊爵雙人房", 3],
  // 執行這一步操作或提供參數：["豪華四人房", 4], ["總統套房", 5]。
  ["豪華四人房", 4], ["總統套房", 5]
]);
// 將金額整理成適合顯示的格式。
const money = value => "NT$ " + Number(value).toLocaleString("zh-TW");

// 建立前端使用的日期格式。
function initDates(fields) {
  // 建立 今天日期 變數，存放 new Intl.DateTimeFormat("sv-SE", { timeZone: "Asia/Taipei" }).format(new Date())。
  const today = new Intl.DateTimeFormat("sv-SE", { timeZone: "Asia/Taipei" }).format(new Date());
  // 預設退房日期為入住日隔天。
  function updateDeparture() {
    // 先判斷 (!fields.check_in.value) return;，符合條件才執行。
    if (!fields.check_in.value) return;
    // 建立 next 變數，存放 new Date(fields.check_in.value + "T00:00:00Z")。
    const next = new Date(fields.check_in.value + "T00:00:00Z");
    // 執行這一步操作或提供參數：next.setUTCDate(next.getUTCDate() + 1);。
    next.setUTCDate(next.getUTCDate() + 1);
    // 執行這一步操作或提供參數：fields.check_out.min = next.toISOString().slice(0, 10);。
    fields.check_out.min = next.toISOString().slice(0, 10);
    // 先判斷 (fields.check_out.value < fields.check_out.min) fields.check_out.value = fields.check…，符合條件才執行。
    if (fields.check_out.value < fields.check_out.min) fields.check_out.value = fields.check_out.min;
  }
  // 設定表單欄位的值：fields.check_in.min = fields.check_in.value = today;。
  fields.check_in.min = fields.check_in.value = today;
  // 執行這一步操作或提供參數：updateDeparture();。
  updateDeparture();
  // 綁定網頁事件，使用者操作時執行這段程式。
  fields.check_in.addEventListener("change", updateDeparture);
}

// 安全地將文字放到 DOM。
function element(tag, text, className = "") {
  // 新建 node 網頁元素，用來顯示資料。
  const node = document.createElement(tag);
  // 將文字顯示在 node，不當成 HTML 執行。
  node.textContent = text;
  // 執行這一步操作或提供參數：node.className = className;。
  node.className = className;
  // 回傳結果或提早結束目前的函式：return node;。
  return node;
}

// 把 API 回傳的房型資料建立成卡片。
function roomCard(room, params) {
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
  row.append(element("h3", room.type_name), element("span", `${room.area_sqm ? room.area_sqm + "㎡ · " : ""}最多 ${room.capacity} 人`, "capacity"));
  // 新建 price 網頁元素，用來顯示資料。
  const price = element("div", "", "price");
  // 將元素加入畫面，顯示前面整理的資料。
  price.append(element("strong", money(room.base_price)), " ／ 晚");
  // 將元素加入畫面，顯示前面整理的資料。
  info.append(row, element("p", room.description ?? ""), price);
  // 新建 actions 網頁元素，用來顯示資料。
  const actions = element("div", "", "d-flex gap-2 mt-2");
  // 有提供空房數時才顯示對應資訊。
  if (room.available_count !== undefined) {
    // 建立 selection 變數，存放 new URLSearchParams(params)。
    const selection = new URLSearchParams(params);
    // 執行這一步操作或提供參數：selection.delete("budget");。
    selection.delete("budget");
    // 執行這一步操作或提供參數：selection.set("type_id", room.type_id);。
    selection.set("type_id", room.type_id);
    // 新建 book 網頁元素，用來顯示資料。
    const book = element("a", "立即預訂", "btn flex-grow-1 text-center");
    // 設定使用者點擊後前往的連結。
    book.href = "/booking?" + selection;
    // 將元素加入畫面，顯示前面整理的資料。
    info.append(element("div", `${room.nights} 晚預估 ${money(room.total_price)} · 可訂 ${room.available_count} 間`, "total"));
    // 將元素加入畫面，顯示前面整理的資料。
    actions.append(book);
  }
  // 建立房型詳情的頁面連結。
  if (room.type_id) {
    // 新建 detail 網頁元素，用來顯示資料。
    const detail = element("a", "詳細介紹 →", "btn-outline-pine text-center" + (room.available_count === undefined ? " flex-grow-1" : ""));
    // 設定使用者點擊後前往的連結。
    detail.href = `/rooms/${room.type_id}`;
    // 將元素加入畫面，顯示前面整理的資料。
    actions.append(detail);
  }
  // 先判斷 (actions.children.length) info.append(actions);，符合條件才執行。
  if (actions.children.length) info.append(actions);
  // 將元素加入畫面，顯示前面整理的資料。
  card.append(img, info);
  // 回傳結果或提早結束目前的函式：return card;。
  return card;
}
