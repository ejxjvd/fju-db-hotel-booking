// 取得首頁空房搜尋相關的 DOM。
const form = document.querySelector("#search");
// 建立 表單欄位 變數，存放 form.elements。
const fields = form.elements;
// 從網頁取得 結果清單 元素，後面可讀取或更新它。
const list = document.querySelector("#list");
// 從網頁取得 heading 元素，後面可讀取或更新它。
const heading = document.querySelector("#heading");
// 從網頁取得 提示區 元素，後面可讀取或更新它。
const notice = document.querySelector("#notice");
// 從網頁取得 reset 元素，後面可讀取或更新它。
const reset = document.querySelector("#reset");
// 執行這一步操作或提供參數：initDates(fields);。
initDates(fields);

// 新搜尋取代前一次請求，避免較慢的舊結果蓋過新條件。
// 紀錄目前進行中的查詢。
let pending;
// 新請求開始時可取消舊請求。
async function loadRooms(params) {
  // 執行這一步操作或提供參數：pending?.abort();。
  pending?.abort();
  // 執行這一步操作或提供參數：pending = new AbortController();。
  pending = new AbortController();
  // 建立 searching 變數，存放 Boolean(params)。
  const searching = Boolean(params);
  // 將文字顯示在 heading，不當成 HTML 執行。
  heading.textContent = searching ? "空房搜尋結果" : "房型介紹";
  // 控制 reset 是否隱藏。
  reset.hidden = !searching;
  // 執行這一步操作或提供參數：list.replaceChildren();。
  list.replaceChildren();
  // 將文字顯示在 提示區，不當成 HTML 執行。
  notice.textContent = "正在讀取房型…";
  // 依使用者有無輸入搜尋條件，選擇相應的 API。
  const url = searching ? "/api/rooms/search?" + params : "/api/room-types";
  // 嘗試執行可能失敗的操作。
  try {
    // 向後端 API 發送 HTTP 請求，取得 HTTP 回應。
    const response = await fetch(url, { signal: pending.signal, cache: "no-store" });
    // 把 HTTP 回應解析為 JSON，供網頁使用。
    const data = await response.json();
    // 先判斷 (!response.ok) {，符合條件才執行。
    if (!response.ok) {
      // 將文字顯示在 提示區，不當成 HTML 執行。
      notice.textContent = data.message || "暫時無法讀取房型。";
      // 回傳結果或提早結束目前的函式：return;。
      return;
    }
    // 執行這一步操作或提供參數：list.replaceChildren(...data.map(room => roomCard(room, params)));。
    list.replaceChildren(...data.map(room => roomCard(room, params)));
    // 將後端結果更新到房型清單。
    if (searching) {
      // 建立 budget 變數，存放 params.get("budget")。
      const budget = params.get("budget");
      // 建立 摘要 變數，存放 params.get("check_in") + " 至 " + params.get("check_out") + " · "。
      const summary = params.get("check_in") + " 至 " + params.get("check_out") + " · "
        // 執行這一步操作或提供參數：+ params.get("guests") + " 人" + (budget ? " · 每晚上限 " + money(budget) : "");。
        + params.get("guests") + " 人" + (budget ? " · 每晚上限 " + money(budget) : "");
      // 將文字顯示在 提示區，不當成 HTML 執行。
      notice.textContent = summary + (data.length ? " · 共 " + data.length + " 種房型"
        // 執行這一步操作或提供參數：: "　查無符合條件的空房，請調整日期、人數或預算。");。
        : "　查無符合條件的空房，請調整日期、人數或預算。");
    // 處理前面條件不成立的情況。
    } else {
      // 將文字顯示在 提示區，不當成 HTML 執行。
      notice.textContent = data.length ? "共 " + data.length + " 種房型，房價以每房每晚計算。" : "目前沒有房型資料。";
    }
  // 捕捉錯誤，讓網頁可以顯示失敗原因。
  } catch (error) {
    // 先判斷 (error.name !== "AbortError") notice.textContent = "暫時無法讀取房型，請稍後再試。";，符合條件才執行。
    if (error.name !== "AbortError") notice.textContent = "暫時無法讀取房型，請稍後再試。";
  }
}
// 使用者送出表單時重新查房。
form.addEventListener("submit", event => {
  // 取消表單原本的送出行為，改由 JavaScript 呼叫 API。
  event.preventDefault();
  // 執行這一步操作或提供參數：loadRooms(new URLSearchParams(new FormData(form)));。
  loadRooms(new URLSearchParams(new FormData(form)));
  // 將畫面捲動至目前操作的區域。
  document.querySelector("#rooms").scrollIntoView();
});
// 綁定網頁事件，使用者操作時執行這段程式。
reset.onclick = () => loadRooms();
// 從網頁取得 browseEl 元素，後面可讀取或更新它。
const browseEl = document.querySelector("#browse");
// 綁定網頁事件，使用者操作時執行這段程式。
if (browseEl) browseEl.onclick = () => loadRooms();
// 透過健康檢查 API 取得資料庫連線狀態。
fetch("/api/health", {cache:"no-store"}).then(r => r.json())
  // 將文字顯示在 .then(data => document.querySelector("#health")，不當成 HTML 執行。
  .then(data => document.querySelector("#health").textContent = data.message)
  // 將文字顯示在 .catch(() => document.querySelector("#health")，不當成 HTML 執行。
  .catch(() => document.querySelector("#health").textContent = "暫時無法確認連線");
// 執行這一步操作或提供參數：loadRooms();。
loadRooms();
