const form = document.querySelector("#ai-recommend");
const fields = form.elements;
const submit = form.querySelector("[type=submit]");
const mode = document.querySelector("#mode");
const notice = document.querySelector("#notice");
const selection = document.querySelector("#selection");
const list = document.querySelector("#list");

const directPanel = document.querySelector("#direct-book-panel");
const directTitle = document.querySelector("#direct-title");
const directSummary = document.querySelector("#direct-summary");
const directForm = document.querySelector("#direct-guest-form");
const directError = document.querySelector("#direct-error");
const directSubmit = document.querySelector("#direct-submit");
const closeDirect = document.querySelector("#close-direct");

const receipt = document.querySelector("#direct-receipt");
const receiptDl = document.querySelector("#receipt-dl");
const cancelOrderBtn = document.querySelector("#cancel-direct-order");
const receiptMsg = document.querySelector("#receipt-msg");

let currentReservationId = null;

function randomHex32() {
  const bytes = new Uint8Array(16);
  crypto.getRandomValues(bytes);
  return Array.from(bytes, b => b.toString(16).padStart(2, "0")).join("");
}

initDates(fields);

for (const button of form.querySelectorAll(".examples button")) {
  button.onclick = () => {
    const sample = button.textContent.trim();
    fields.text.value = sample;
    if (sample.includes("兩晚") && fields.check_in.value) {
      const end = new Date(fields.check_in.value + "T00:00:00Z");
      end.setUTCDate(end.getUTCDate() + 2);
      fields.check_out.value = end.toISOString().slice(0, 10);
    }
    if (sample.includes("一人")) fields.guests.value = 1;
    else if (sample.includes("兩人") || sample.includes("兩個")) fields.guests.value = 2;
    else if (sample.includes("四人") || sample.includes("四個")) fields.guests.value = 4;
    fields.text.focus();
  };
}

closeDirect.onclick = () => {
  directPanel.hidden = true;
  directError.textContent = "";
};

function openDirectBooking(room, checkIn, checkOut, guests) {
  receipt.hidden = true;
  receiptMsg.textContent = "";
  directError.textContent = "";
  directForm.elements.type_id.value = room.type_id;
  directForm.elements.check_in.value = checkIn;
  directForm.elements.check_out.value = checkOut;
  directForm.elements.guests.value = guests;
  directForm.dataset.idempotencyKey = randomHex32();
  directTitle.textContent = `直接訂房：${room.type_name}`;
  directSummary.textContent = `${checkIn} 至 ${checkOut}（${room.nights} 晚）· ${guests} 人 · 預估總額 ${money(room.total_price)} · 目前可訂 ${room.available_count} 間`;
  directPanel.hidden = false;
  directSubmit.disabled = false;
  directPanel.scrollIntoView({ behavior: "smooth", block: "start" });
}

form.addEventListener("submit", async event => {
  event.preventDefault();
  list.innerHTML = "";
  selection.textContent = "";
  directPanel.hidden = true;
  mode.textContent = "正在搜尋最適合您的空房…";
  mode.classList.remove("rejected-title");
  notice.classList.remove("rejected-box");
  notice.textContent = "正在為您比對空房與房型特色…";
  submit.disabled = true;

  const input = {
    check_in: fields.check_in.value,
    check_out: fields.check_out.value,
    guests: fields.guests.value,
    text: fields.text.value.trim(),
  };

  try {
    const response = await fetch("/api/recommend", {
      method: "POST",
      headers: { "Content-Type": "application/json", "X-CSRF-Token": form.dataset.csrf },
      body: JSON.stringify(input),
      signal: AbortSignal.timeout(35000),
    });
    const result = await response.json();
    if (!response.ok) {
      if (result.status === "rejected_off_topic") {
        mode.textContent = "此問題超出訂房服務範圍";
        mode.classList.add("rejected-title");
        notice.classList.add("rejected-box");
      } else {
        mode.textContent = "請調整查詢內容";
      }
      notice.textContent = result.message || "查詢未完成。";
      return;
    }

    mode.textContent = result.mode;
    notice.textContent = result.message;
    const c = result.conditions;
    const resolvedCheckIn = c.check_in || input.check_in;
    const resolvedCheckOut = c.check_out || input.check_out;
    fields.check_in.value = resolvedCheckIn;
    fields.check_out.value = resolvedCheckOut;
    fields.guests.value = c.guests;
    const summary = [resolvedCheckIn + " 至 " + resolvedCheckOut, c.nights + " 晚", c.guests + " 人"];
    if (c.nightly_budget !== null) summary.push("每晚上限 " + money(c.nightly_budget));
    if (c.total_budget !== null) summary.push("總預算 " + money(c.total_budget));
    if (c.strict_budget_matched === false) summary.push("已推薦最接近替代房型");
    summary.push(...(c.preferences || []));
    selection.textContent = summary.join(" · ");

    for (const room of result.rooms) {
      const card = document.createElement("article");
      const img = new Image();
      img.src = "/static/images/" + (photos.get(room.type_name) ?? 0) + ".jpg";
      img.alt = room.type_name + "空間示意";

      const info = element("div", "", "info");
      const row = element("div", "", "d-flex justify-content-between align-items-center flex-wrap gap-2");
      row.append(element("h3", room.type_name), element("span", `${room.floor_range || ""} · 最多 ${room.capacity} 人`, "capacity"));
      const rating = room.review_count
        ? `★ ${Number(room.average_rating).toFixed(1)} ／ 5 · ${room.review_count} 則評價`
        : "尚無評價";
      const price = element("div", "", "price");
      price.append(element("strong", money(room.base_price)), " ／ 晚");
      const total = element("div", `${room.nights} 晚預估 ${money(room.total_price)} · 可訂 ${room.available_count} 間`, "total");

      const btnRow = element("div", "", "d-flex gap-2");
      const directBtn = element("button", "直接在此訂房", "btn flex-grow-1");
      directBtn.type = "button";
      directBtn.onclick = () => openDirectBooking(room, resolvedCheckIn, resolvedCheckOut, c.guests);
      const detailLink = element("a", "詳細介紹", "btn-outline-pine text-center");
      detailLink.href = `/rooms/${room.type_id}`;
      btnRow.append(directBtn, detailLink);

      info.append(
        row,
        element("p", room.window_view ? `窗戶採光：${room.window_view}` : (room.description ?? ""), "spec-line"),
        element("strong", rating, "score"),
        element("p", room.reason, "why"),
        price,
        total,
        btnRow,
      );
      card.append(img, info);
      list.append(card);
    }

    if (!result.rooms.length) notice.textContent += " 查無符合條件的空房，請調整日期。";
    mode.scrollIntoView({ block: "nearest" });
  } catch {
    mode.textContent = "暫時無法推薦";
    notice.textContent = "查詢未完成，請稍後重試。";
  } finally {
    submit.disabled = false;
  }
});

const NAME_RE = /^[\p{L}](?:[\p{L}\s'\-·•]{0,38}[\p{L}])?$/u;
function validateGuestName(val, label) {
  const s = (val || "").normalize("NFKC").trim().replace(/\s+/g, " ");
  if (!s || !NAME_RE.test(s) || /\d/.test(s)) {
    return `請填寫真實有效的${label}（僅限中英文姓名，不可包含數字或符號）。`;
  }
  return "";
}

directForm.addEventListener("submit", async event => {
  event.preventDefault();
  directError.textContent = "";
  const lnErr = validateGuestName(directForm.elements.last_name.value, "姓氏");
  const fnErr = validateGuestName(directForm.elements.first_name.value, "名字");
  if (lnErr || fnErr) {
    directError.textContent = lnErr || fnErr;
    return;
  }
  directSubmit.disabled = true;
  directSubmit.textContent = "正在為您保留房間…";

  const payload = {
    type_id: directForm.elements.type_id.value,
    check_in: directForm.elements.check_in.value,
    check_out: directForm.elements.check_out.value,
    guests: directForm.elements.guests.value,
    last_name: directForm.elements.last_name.value.trim(),
    first_name: directForm.elements.first_name.value.trim(),
    email: directForm.elements.email.value.trim(),
    phone: directForm.elements.phone.value.trim(),
  };

  try {
    const response = await fetch("/api/reservations", {
      method: "POST",
      headers: {
        "Content-Type": "application/json",
        "X-CSRF-Token": form.dataset.csrf,
        "Idempotency-Key": directForm.dataset.idempotencyKey,
      },
      body: JSON.stringify(payload),
    });
    const body = await response.json();
    if (!response.ok) {
      directError.textContent = body.message || "訂房失敗，請檢查欄位後再試。";
      if (response.status === 400) directForm.dataset.idempotencyKey = randomHex32();
      return;
    }

    currentReservationId = body.reservation_id;
    directPanel.hidden = true;
    receiptDl.innerHTML = "";
    const pairs = [
      ["訂房編號", body.reservation_id],
      ["入住樓層／房號", `${body.type_name} · ${body.floor} · ${body.room_number} 號房`],
      ["入住／退房", `${body.check_in} 至 ${body.check_out}（${body.nights} 晚）`],
      ["住宿總金額", money(body.total_price)],
      ["訂單狀態", `${body.status}（現場付款預約制）`],
    ];
    for (const [k, v] of pairs) receiptDl.append(element("dt", k), element("dd", String(v)));
    cancelOrderBtn.hidden = false;
    cancelOrderBtn.disabled = false;
    receiptMsg.textContent = "";
    receipt.hidden = false;
    receipt.scrollIntoView({ behavior: "smooth", block: "start" });
  } catch {
    directError.textContent = "連線中斷，請先至「我的訂房」確認是否已成立。";
  } finally {
    directSubmit.disabled = false;
    directSubmit.textContent = "確認立即訂房（現場付款預約制）";
  }
});

cancelOrderBtn.addEventListener("click", async () => {
  if (!currentReservationId || cancelOrderBtn.disabled) return;
  if (!confirm("確定取消此筆訂房？房間將立即釋放。")) return;
  cancelOrderBtn.disabled = true;
  try {
    const res = await fetch(`/api/reservations/${currentReservationId}/cancel`, {
      method: "POST",
      headers: { "Content-Type": "application/json", "X-CSRF-Token": form.dataset.csrf },
      body: JSON.stringify({}),
    });
    const body = await res.json();
    receiptMsg.textContent = body.message || "處理完成。";
    if (res.ok) {
      cancelOrderBtn.hidden = true;
      currentReservationId = null;
      return;
    }
  } catch {
    receiptMsg.textContent = "無法連線至伺服器。";
  }
  cancelOrderBtn.disabled = false;
});
