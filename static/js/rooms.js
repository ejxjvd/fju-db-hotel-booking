const form = document.querySelector("#search");
const fields = form.elements;
const list = document.querySelector("#list");
const heading = document.querySelector("#heading");
const notice = document.querySelector("#notice");
const reset = document.querySelector("#reset");
initDates(fields);

// 新搜尋取代前一次請求，避免較慢的舊結果蓋過新條件。
let pending;
async function loadRooms(params) {
  pending?.abort();
  pending = new AbortController();
  const searching = Boolean(params);
  heading.textContent = searching ? "空房搜尋結果" : "房型介紹";
  reset.hidden = !searching;
  list.replaceChildren();
  notice.textContent = "正在讀取房型…";
  const url = searching ? "/api/rooms/search?" + params : "/api/room-types";
  try {
    const response = await fetch(url, { signal: pending.signal, cache: "no-store" });
    const data = await response.json();
    if (!response.ok) {
      notice.textContent = data.message || "暫時無法讀取房型。";
      return;
    }
    list.replaceChildren(...data.map(room => roomCard(room, params)));
    if (searching) {
      const budget = params.get("budget");
      const summary = params.get("check_in") + " 至 " + params.get("check_out") + " · "
        + params.get("guests") + " 人" + (budget ? " · 每晚上限 " + money(budget) : "");
      notice.textContent = summary + (data.length ? " · 共 " + data.length + " 種房型"
        : "　查無符合條件的空房，請調整日期、人數或預算。");
    } else {
      notice.textContent = data.length ? "共 " + data.length + " 種房型，房價以每房每晚計算。" : "目前沒有房型資料。";
    }
  } catch (error) {
    if (error.name !== "AbortError") notice.textContent = "暫時無法讀取房型，請稍後再試。";
  }
}
form.addEventListener("submit", event => {
  event.preventDefault();
  loadRooms(new URLSearchParams(new FormData(form)));
  document.querySelector("#rooms").scrollIntoView();
});
reset.onclick = () => loadRooms();
const browseEl = document.querySelector("#browse");
if (browseEl) browseEl.onclick = () => loadRooms();
fetch("/api/health", {cache:"no-store"}).then(r => r.json())
  .then(data => document.querySelector("#health").textContent = data.message)
  .catch(() => document.querySelector("#health").textContent = "暫時無法確認連線");
loadRooms();
