const form = document.querySelector("#review-form");
const message = document.querySelector("#feedback-message");
const scores = document.querySelector("#scores");
const comments = document.querySelector("#comments");
const title = document.querySelector("#list-title");
let currentRequest;

// 公開評論一律使用純文字節點，使用者輸入的標籤不會被解析。
function node(tag, text) {
  const item = document.createElement(tag);
  item.textContent = text;
  return item;
}

function average(row) {
  return row.review_count ? "★ " + row.average_rating.toFixed(1) + " ／ 5　·　" + row.review_count + " 則" : "尚無評價";
}

async function getJSON(url, signal) {
  const response = await fetch(url, {signal});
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
      article.append(node("h3", row.type_name), stars, node("p", row.comment ?? ""),
        node("small", "匿名旅客　·　" + row.review_date));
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

document.querySelector(".all-reviews").onclick = () => showReviews();
form.addEventListener("submit", async event => {
  event.preventDefault();
  const submit = form.querySelector("button");
  if (submit.disabled) return;
  submit.disabled = true;
  message.textContent = "正在提交…";
  const data = Object.fromEntries(new FormData(form));
  data.rating = Number(data.rating);
  try {
    const response = await fetch("/api/reviews", {
      method: "POST",
      headers: {"Content-Type":"application/json", "X-CSRF-Token":form.dataset.csrf},
      body: JSON.stringify(data)
    });
    const result = await response.json();
    if (!response.ok) {
      message.textContent = result.message || "無法提交評價。";
      return;
    }
    form.reset();
    message.textContent = "評價提交成功，已匿名刊登。";
    await refresh();
  } catch {
    message.textContent = "未收到結果，請重新整理後確認。";
  } finally {
    submit.disabled = false;
  }
});
refresh();
