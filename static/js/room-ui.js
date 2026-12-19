const photos = new Map([
  ["標準單人房", 1], ["豪華雙人房", 2], ["尊爵雙人房", 3],
  ["豪華四人房", 4], ["總統套房", 5]
]);
const money = value => "NT$ " + Number(value).toLocaleString("zh-TW");

// 使用台北日期；只對日曆日加一天，避免瀏覽器時區造成偏移。
function initDates(fields) {
  const today = new Intl.DateTimeFormat("sv-SE", {timeZone: "Asia/Taipei"}).format(new Date());
  function updateDeparture() {
    if (!fields.check_in.value) return;
    const next = new Date(fields.check_in.value + "T00:00:00Z");
    next.setUTCDate(next.getUTCDate() + 1);
    fields.check_out.min = next.toISOString().slice(0, 10);
    if (fields.check_out.value < fields.check_out.min) fields.check_out.value = fields.check_out.min;
  }
  fields.check_in.min = fields.check_in.value = today;
  updateDeparture();
  fields.check_in.addEventListener("change", updateDeparture);
}

function element(tag, text, className = "") {
  const node = document.createElement(tag);
  node.textContent = text;
  node.className = className;
  return node;
}

function roomCard(room, params) {
  const card = document.createElement("article");
  const img = new Image();
  img.src = "/static/images/" + (photos.get(room.type_name) ?? 0) + ".jpg";
  img.alt = room.type_name + "空間示意";
  const info = element("div", "", "info");
  const row = element("div", "", "d-flex justify-content-between align-items-center flex-wrap gap-2");
  row.append(element("h3", room.type_name), element("span", "最多 " + room.capacity + " 人", "capacity"));
  const price = element("div", "", "price");
  price.append(element("strong", money(room.base_price)), " ／ 晚");
  info.append(row, element("p", room.description ?? ""), price);
  if (room.available_count !== undefined) {
    // 沿用產生本次結果的條件，不讀取尚未重新搜尋的欄位。
    const selection = new URLSearchParams(params);
    selection.delete("budget");
    selection.set("type_id", room.type_id);
    const book = element("a", "預訂", "btn");
    book.href = "/booking?" + selection;
    info.append(element("div", room.nights + " 晚預估 " + money(room.total_price)
      + " · 可訂 " + room.available_count + " 間", "total"), book);
  }
  card.append(img, info);
  return card;
}

