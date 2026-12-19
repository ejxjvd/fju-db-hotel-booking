const box = document.querySelector("#review-box");
const csrf = box.dataset.csrf;
const lookupForm = document.querySelector("#rev-lookup-form");
const picker = document.querySelector("#stay-picker");
const submitForm = document.querySelector("#review-form");
const authModeInput = document.querySelector("#auth-mode-input");
const directFields = document.querySelector("#direct-id-fields");
const directPhoneWrap = document.querySelector("#direct-phone-wrap");
const legacyCodeWrap = document.querySelector("#legacy-code-wrap");
const selectedBanner = document.querySelector("#selected-stay-banner");
const message = document.querySelector("#feedback-message");
const scores = document.querySelector("#scores");
const comments = document.querySelector("#comments");
const title = document.querySelector("#list-title");
const tabs = document.querySelectorAll(".mode-tab");

let currentRequest;
let selectedStayId = null;
let verifiedCreds = {};

function node(tag, text, cls = "") {
  const item = document.createElement(tag);
  item.textContent = text;
  if (cls) item.className = cls;
  return item;
}

function average(row) {
  return row.review_count ? `★ ${row.average_rating.toFixed(1)} ／ 5　·　${row.review_count} 則` : "尚無評價";
}

tabs.forEach(tab => {
  tab.addEventListener("click", () => {
    const mode = tab.dataset.auth;
    authModeInput.value = mode;
    tabs.forEach(t => t.classList.toggle("active", t === tab));
    lookupForm.hidden = mode !== "phone_email";
    picker.hidden = mode !== "phone_email" || !picker.children.length;
    selectedBanner.hidden = mode !== "phone_email" || !selectedStayId;
    directFields.hidden = mode === "phone_email";
    directPhoneWrap.hidden = mode !== "reservation_phone";
    legacyCodeWrap.hidden = mode !== "review_code";
    submitForm.elements.reservation_id.required = mode !== "phone_email";
    submitForm.elements.direct_phone.required = mode === "reservation_phone";
    submitForm.elements.review_code.required = mode === "review_code";
    message.textContent = "";
  });
});

async function getJSON(url, signal) {
  const response = await fetch(url, { signal });
  if (!response.ok) throw new Error();
  return response.json();
}

async function showReviews(type) {
  currentRequest?.abort();
  currentRequest = new AbortController();
  for (const button of scores.children) {
    button.setAttribute("aria-pressed", String(button.value === String(type?.type_id)));
  }
  title.textContent = type ? type.type_name : "所有評論";
  comments.textContent = "載入中…";
  try {
    const query = type ? "?type_id=" + type.type_id : "";
    const rows = await getJSON("/api/reviews" + query, currentRequest.signal);
    comments.replaceChildren(...rows.map(row => {
      const article = document.createElement("article");
      const stars = node("strong", "★".repeat(row.rating));
      stars.setAttribute("aria-label", row.rating + " 顆星");
      article.append(node("h3", row.type_name), stars, node("p", row.comment ?? ""), node("small", `匿名旅客　·　${row.review_date}`));
      return article;
    }));
    if (!rows.length) comments.textContent = "尚無評價";
  } catch (error) {
    if (error.name !== "AbortError") comments.textContent = "暫時無法讀取評論。";
  }
}

async function refresh() {
  const overall = document.querySelector("#overall");
  try {
    const data = await getJSON("/api/reviews/summary");
    overall.textContent = "整體評分　" + average(data.overall);
    scores.replaceChildren(...data.room_types.map(type => {
      const button = document.createElement("button");
      button.value = type.type_id;
      button.append(node("strong", type.type_name), node("span", average(type)));
      button.onclick = () => showReviews(type);
      return button;
    }));
  } catch {
    overall.textContent = "暫時無法讀取評分。";
  }
  await showReviews();
}

lookupForm.addEventListener("submit", async e => {
  e.preventDefault();
  message.textContent = "正在查詢已完成住宿…";
  picker.innerHTML = "";
  picker.hidden = true;
  selectedStayId = null;
  selectedBanner.hidden = true;

  verifiedCreds = {
    phone: lookupForm.elements.phone.value.trim(),
    email: lookupForm.elements.email.value.trim(),
  };

  try {
    const res = await fetch("/api/reviews/lookup", {
      method: "POST",
      headers: { "Content-Type": "application/json", "X-CSRF-Token": csrf },
      body: JSON.stringify(verifiedCreds),
    });
    const body = await res.json();
    if (!res.ok) {
      message.textContent = body.message || "查無符合條件的已完成住宿。";
      return;
    }

    picker.append(node("p", `共找到 ${body.stays.length} 筆已完成住宿，請點選「待評價」項目：`, "muted-note mb-2"));
    let firstAvailable = null;
    for (const s of body.stays) {
      const item = document.createElement("button");
      item.type = "button";
      item.className = "stay-pick-btn" + (s.can_submit ? "" : " disabled");
      item.disabled = !s.can_submit;
      const badge = s.already_reviewed ? `已評價（${s.my_rating}★）` : (s.expired ? "已逾 30 天" : "可評價");
      item.append(
        node("strong", `#${s.reservation_id} · ${s.type_name}（${s.floor} · ${s.room_number}）`),
        node("span", `${s.check_in} ～ ${s.check_out} · ${badge}`),
      );
      if (s.can_submit) {
        if (!firstAvailable) firstAvailable = { btn: item, stay: s };
        item.onclick = () => selectStay(item, s);
      }
      picker.append(item);
    }
    picker.hidden = false;
    if (firstAvailable) {
      selectStay(firstAvailable.btn, firstAvailable.stay);
      message.textContent = "已自動幫您選取最新一筆待評住宿，填寫星等與評論即可送出！";
    } else {
      message.textContent = "目前所有已完成住宿皆已評價或已超過 30 天期限。";
    }
  } catch {
    message.textContent = "連線失敗，請稍後再試。";
  }
});

function selectStay(btn, s) {
  picker.querySelectorAll(".stay-pick-btn").forEach(b => b.classList.remove("selected"));
  btn.classList.add("selected");
  selectedStayId = s.reservation_id;
  selectedBanner.textContent = `準備評價：#${s.reservation_id} · ${s.type_name}（${s.floor} · ${s.room_number} 號房，${s.check_in}～${s.check_out}）`;
  selectedBanner.hidden = false;
}

document.querySelector(".all-reviews").onclick = () => showReviews();

submitForm.addEventListener("submit", async event => {
  event.preventDefault();
  const btn = document.querySelector("#review-submit-btn");
  if (btn.disabled) return;
  const mode = authModeInput.value;

  const payload = {
    auth_mode: mode,
    rating: Number(submitForm.elements.rating.value),
    comment: submitForm.elements.comment.value.trim(),
  };

  if (mode === "phone_email") {
    if (!selectedStayId) {
      message.textContent = "請先查詢並點選一筆待評價住宿。";
      return;
    }
    payload.reservation_id = selectedStayId;
    payload.phone = verifiedCreds.phone;
    payload.email = verifiedCreds.email;
  } else if (mode === "reservation_phone") {
    payload.reservation_id = submitForm.elements.reservation_id.value.trim();
    payload.phone = submitForm.elements.direct_phone.value.trim();
  } else {
    payload.reservation_id = submitForm.elements.reservation_id.value.trim();
    payload.review_code = submitForm.elements.review_code.value.trim();
  }

  btn.disabled = true;
  message.textContent = "正在提交…";
  try {
    const response = await fetch("/api/reviews", {
      method: "POST",
      headers: { "Content-Type": "application/json", "X-CSRF-Token": csrf },
      body: JSON.stringify(payload),
    });
    const result = await response.json();
    if (!response.ok) {
      message.textContent = result.message || "無法提交評價。";
      return;
    }
    submitForm.reset();
    selectedStayId = null;
    selectedBanner.hidden = true;
    picker.innerHTML = "";
    picker.hidden = true;
    message.textContent = "評價提交成功，已匿名刊登！";
    await refresh();
  } catch {
    message.textContent = "未收到結果，請重新整理後確認。";
  } finally {
    btn.disabled = false;
  }
});

refresh();
