const form = document.querySelector("#lookup-form");
const tabs = document.querySelectorAll(".mode-tab");
const emailField = document.querySelector("#email-field");
const idField = document.querySelector("#id-field");
const msgEl = document.querySelector("#lookup-msg");
const resultEl = document.querySelector("#bookings-result");

let activeMode = "email";
let lastCreds = {};

tabs.forEach(tab => {
  tab.addEventListener("click", () => {
    activeMode = tab.dataset.mode;
    tabs.forEach(t => t.classList.toggle("active", t === tab));
    emailField.hidden = activeMode !== "email";
    idField.hidden = activeMode !== "id";
    form.elements.email.required = activeMode === "email";
    form.elements.reservation_id.required = activeMode === "id";
  });
});

const STATUS_BADGE = {
  Confirmed: { label: "已確認（現場付款）", cls: "st-occupied" },
  Pending: { label: "待確認", cls: "st-cleaning" },
  Completed: { label: "已完成住宿", cls: "st-available" },
  Cancelled: { label: "已取消", cls: "st-maintenance" },
};

function renderBookings(bookings) {
  resultEl.innerHTML = "";
  if (!bookings.length) {
    resultEl.textContent = "目前沒有符合條件的訂房紀錄。";
    return;
  }
  const grid = document.createElement("div");
  grid.className = "bookings-list";

  for (const b of bookings) {
    const card = document.createElement("article");
    card.className = "panel booking-item";
    const st = STATUS_BADGE[b.status] || { label: b.status, cls: "st-occupied" };

    const head = document.createElement("div");
    head.className = "d-flex justify-content-between align-items-center flex-wrap gap-2";
    const title = document.createElement("h3");
    title.textContent = `#${b.reservation_id} · ${b.type_name}（${b.floor} · ${b.room_number} 號房）`;
    const badge = document.createElement("span");
    badge.className = `legend-item ${st.cls}`;
    badge.textContent = st.label;
    head.append(title, badge);

    const meta = document.createElement("p");
    meta.className = "mt-2 mb-2";
    meta.textContent = `入住 ${b.check_in} → 退房 ${b.check_out}（${b.nights} 晚 · ${b.guest_count} 人）｜ 總額 NT$ ${Number(b.total_price).toLocaleString("zh-TW")}`;

    const actions = document.createElement("div");
    actions.className = "d-flex flex-wrap gap-2 mt-2";

    if (b.can_cancel) {
      const cancelBtn = document.createElement("button");
      cancelBtn.type = "button";
      cancelBtn.className = "btn-outline-danger px-3";
      cancelBtn.textContent = "取消訂房（釋放房間）";
      cancelBtn.onclick = async () => {
        if (!confirm(`確定取消訂房 #${b.reservation_id}（${b.floor} · ${b.room_number} 號房）？取消後房間將立即釋放。`)) return;
        cancelBtn.disabled = true;
        try {
          const r = await fetch(`/api/reservations/${b.reservation_id}/cancel`, {
            method: "POST",
            headers: { "Content-Type": "application/json", "X-CSRF-Token": form.dataset.csrf },
            body: JSON.stringify(lastCreds),
          });
          const body = await r.json();
          msgEl.textContent = body.message || "處理完成。";
          if (r.ok) await executeLookup();
        } catch {
          msgEl.textContent = "連線失敗，請稍後再試。";
        } finally {
          cancelBtn.disabled = false;
        }
      };
      actions.append(cancelBtn);
    }

    if (b.can_delete) {
      const delBtn = document.createElement("button");
      delBtn.type = "button";
      delBtn.className = "all-reviews px-2";
      delBtn.textContent = "永久刪除此已取消紀錄";
      delBtn.onclick = async () => {
        if (!confirm(`確定永久刪除已取消紀錄 #${b.reservation_id}？此操作不可復原。`)) return;
        delBtn.disabled = true;
        try {
          const r = await fetch(`/api/reservations/${b.reservation_id}`, {
            method: "DELETE",
            headers: { "Content-Type": "application/json", "X-CSRF-Token": form.dataset.csrf },
            body: JSON.stringify(lastCreds),
          });
          const body = await r.json();
          msgEl.textContent = body.message || "已刪除。";
          if (r.ok) await executeLookup();
        } catch {
          msgEl.textContent = "連線失敗，請稍後再試。";
        } finally {
          delBtn.disabled = false;
        }
      };
      actions.append(delBtn);
    }

    if (b.can_review) {
      const revLink = document.createElement("a");
      revLink.className = "btn px-3";
      revLink.href = "/reviews#review-box";
      revLink.textContent = "前往評價此住宿 →";
      actions.append(revLink);
    } else if (b.already_reviewed) {
      const done = document.createElement("span");
      done.className = "muted-note align-self-center";
      done.textContent = "已完成評價 ✓";
      actions.append(done);
    }

    card.append(head, meta, actions);
    grid.append(card);
  }
  resultEl.append(grid);
}

async function executeLookup() {
  msgEl.textContent = "查詢中…";
  try {
    const res = await fetch("/api/my-bookings/lookup", {
      method: "POST",
      headers: { "Content-Type": "application/json", "X-CSRF-Token": form.dataset.csrf },
      body: JSON.stringify(lastCreds),
    });
    const body = await res.json();
    if (!res.ok) {
      resultEl.innerHTML = "";
      msgEl.textContent = body.message || "查無符合條件的訂房紀錄。";
      return;
    }
    msgEl.textContent = `共找到 ${body.bookings.length} 筆訂房紀錄。`;
    renderBookings(body.bookings);
  } catch {
    msgEl.textContent = "連線失敗，請稍後再試。";
  }
}

form.addEventListener("submit", async e => {
  e.preventDefault();
  lastCreds = { phone: form.elements.phone.value.trim() };
  if (activeMode === "email") {
    lastCreds.email = form.elements.email.value.trim();
  } else {
    lastCreds.reservation_id = form.elements.reservation_id.value.trim();
  }
  await executeLookup();
});
