const fmtMoney = v => "NT$ " + Number(v || 0).toLocaleString("zh-TW");
const fmtInt = v => Number(v || 0).toLocaleString("zh-TW");

async function loadAnalytics() {
  try {
    const res = await fetch("/api/analytics");
    if (!res.ok) throw new Error();
    const data = await res.json();
    const o = data.overall;
    document.querySelector("#kpi-orders").textContent = fmtInt(o.active_orders) + " 筆";
    document.querySelector("#kpi-revenue").textContent = fmtMoney(o.total_revenue);
    document.querySelector("#kpi-avg").textContent = fmtMoney(o.avg_order_amount);
    document.querySelector("#kpi-minmax").textContent = fmtMoney(o.max_order_amount) + " / " + fmtMoney(o.min_order_amount);

    const revBody = document.querySelector("#revenue-body");
    revBody.innerHTML = "";
    if (!data.revenue_by_type.length) {
      revBody.innerHTML = '<tr><td colspan="7">目前無有效訂單資料。</td></tr>';
    } else {
      for (const row of data.revenue_by_type) {
        const tr = document.createElement("tr");
        [row.type_name, fmtInt(row.booking_count), fmtMoney(row.total_revenue),
         fmtMoney(row.avg_order_amount), fmtMoney(row.max_order_amount),
         fmtMoney(row.min_order_amount), fmtMoney(row.paid_revenue)].forEach(val => {
          const td = document.createElement("td");
          td.textContent = val;
          tr.append(td);
        });
        revBody.append(tr);
      }
    }

    const ratedBody = document.querySelector("#rated-body");
    ratedBody.innerHTML = "";
    if (!data.top_rated_types.length) {
      ratedBody.innerHTML = '<tr><td colspan="3">尚無符合條件的高評價房型。</td></tr>';
    } else {
      for (const row of data.top_rated_types) {
        const tr = document.createElement("tr");
        [row.type_name, fmtInt(row.review_count) + " 則", "★ " + Number(row.average_rating).toFixed(2)].forEach(val => {
          const td = document.createElement("td");
          td.textContent = val;
          tr.append(td);
        });
        ratedBody.append(tr);
      }
    }

    const invBody = document.querySelector("#inventory-body");
    invBody.innerHTML = "";
    for (const row of data.room_inventory) {
      const tr = document.createElement("tr");
      [row.type_name, fmtInt(row.total_rooms), fmtInt(row.available_status_rooms),
       fmtInt(row.cleaning_rooms), fmtInt(row.maintenance_rooms)].forEach(val => {
        const td = document.createElement("td");
        td.textContent = val;
        tr.append(td);
      });
      invBody.append(tr);
    }
  } catch {
    document.querySelector("#revenue-body").innerHTML = '<tr><td colspan="7">無法載入分析資料，請確認資料庫連線。</td></tr>';
  }
}

const tester = document.querySelector("#avail-tester");
if (tester) {
  initDates(tester.elements);
  tester.addEventListener("submit", async event => {
    event.preventDefault();
    const notice = document.querySelector("#avail-notice");
    const box = document.querySelector("#avail-results");
    box.innerHTML = "";
    notice.textContent = "查詢中…";
    const params = new URLSearchParams({
      check_in: tester.elements.check_in.value,
      check_out: tester.elements.check_out.value,
      guests: tester.elements.guests.value
    });
    try {
      const res = await fetch("/api/rooms/search?" + params);
      const body = await res.json();
      if (!res.ok) {
        notice.textContent = body.message || "查詢失敗。";
        return;
      }
      notice.textContent = `找到 ${body.length} 種符合條件之可訂房型（已排除清潔、維修與日期重疊之有效訂單）。`;
      for (const r of body) {
        const chip = document.createElement("div");
        chip.className = "avail-chip";
        const strong = document.createElement("strong");
        strong.textContent = r.type_name;
        const meta = document.createElement("span");
        meta.textContent = `可訂 ${r.available_count} 間 · ${r.nights} 晚 ${fmtMoney(r.total_price)}`;
        chip.append(strong, meta);
        box.append(chip);
      }
    } catch {
      notice.textContent = "連線失敗，請稍後重試。";
    }
  });
}

loadAnalytics();
