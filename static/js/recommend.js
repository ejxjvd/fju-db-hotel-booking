const form = document.querySelector("#recommend");
const fields = form.elements;
const submit = form.querySelector("[type=submit]");
const mode = document.querySelector("#mode");
const notice = document.querySelector("#notice");
const selection = document.querySelector("#selection");
const list = document.querySelector("#list");
const enabled = form.dataset.enabled === "yes";
initDates(fields);

for (const button of form.querySelectorAll(".examples button")) {
  button.onclick = () => {
    fields.text.value = button.textContent;
    if (fields.text.value.includes("三晚") && fields.check_in.value) {
      const end = new Date(fields.check_in.value + "T00:00:00Z");
      end.setUTCDate(end.getUTCDate() + 3);
      fields.check_out.value = end.toISOString().slice(0, 10);
    }
    fields.text.focus();
  };
}

form.addEventListener("submit", async event => {
  event.preventDefault();
  if (submit.disabled) return;
  const input = Object.fromEntries(new FormData(form));
  submit.disabled = true;
  mode.textContent = enabled ? "AI 正在處理住宿需求…" : "一般條件推薦";
  notice.textContent = "正在比對空房與預算…";
  selection.textContent = "";
  list.replaceChildren();
  try {
    const response = await fetch("/api/recommend", {
      method: "POST", headers: {"Content-Type":"application/json","X-CSRF-Token":form.dataset.csrf},
      body: JSON.stringify(input), signal: AbortSignal.timeout(30000)
    });
    if (!response.ok) {
      mode.textContent = "暫時無法推薦";
      notice.textContent = response.status === 413 ? "輸入內容過長。" : (await response.json()).message;
      return;
    }
    const result = await response.json();
    mode.textContent = result.mode;
    notice.textContent = result.message;
    const c = result.conditions;
    const resolvedCheckIn = c.check_in || input.check_in;
    const resolvedCheckOut = c.check_out || input.check_out;
    fields.check_in.value = resolvedCheckIn;
    fields.check_out.value = resolvedCheckOut;
    const summary = [resolvedCheckIn + " 至 " + resolvedCheckOut, c.nights + " 晚", c.guests + " 人"];
    if (c.nightly_budget !== null) summary.push("每晚上限 " + money(c.nightly_budget));
    if (c.total_budget !== null) summary.push("總預算 " + money(c.total_budget));
    if (c.strict_budget_matched === false) summary.push("已推薦最接近替代房型");
    summary.push(...c.preferences);
    selection.textContent = summary.join(" · ");
    const params = new URLSearchParams({check_in: resolvedCheckIn, check_out: resolvedCheckOut, guests: c.guests});
    for (const room of result.rooms) {
      const card = roomCard(room, params);
      const rating = room.review_count ? "★ " + room.average_rating.toFixed(1) + " ／ 5 · " + room.review_count + " 則評價" : "尚無評價";
      card.querySelector(".price").before(element("strong", rating, "score"), element("p", room.reason, "why"));
      list.append(card);
    }
    if (!result.rooms.length) notice.textContent += " 查無符合條件的空房，請調整日期、人數或預算。";
    mode.scrollIntoView({block:"nearest"});
  } catch {
    mode.textContent = "暫時無法推薦";
    notice.textContent = "查詢未完成，請稍後重試。";
  } finally {
    submit.disabled = false;
  }
});
