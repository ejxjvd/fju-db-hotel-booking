const fmtMoney = v => "NT$ " + Number(v || 0).toLocaleString("zh-TW");
const fmtInt = v => Number(v || 0).toLocaleString("zh-TW");

const STATUS_META = {
  Available: { label: "空房可訂", cls: "st-available" },
  Occupied: { label: "已預訂／入住", cls: "st-occupied" },
  Cleaning: { label: "清潔中", cls: "st-cleaning" },
  Maintenance: { label: "維修中", cls: "st-maintenance" },
};

const rangeForm = document.querySelector("#range-form");
const startInput = rangeForm.elements.start_date;
const endInput = rangeForm.elements.end_date;
const targetDateInput = document.querySelector("#target-date");
const filterStatus = document.querySelector("#filter-status");
const presetButtons = Array.from(document.querySelectorAll(".preset-btn"));

let activeRangeMode = "custom";

function taipeiTodayIso() {
  const parts = new Intl.DateTimeFormat("en-CA", {
    timeZone: "Asia/Taipei",
    year: "numeric",
    month: "2-digit",
    day: "2-digit",
  }).formatToParts(new Date());
  const map = Object.fromEntries(parts.map(p => [p.type, p.value]));
  return `${map.year}-${map.month}-${map.day}`;
}

function addDays(isoDate, delta) {
  const d = new Date(isoDate + "T00:00:00Z");
  d.setUTCDate(d.getUTCDate() + delta);
  return d.toISOString().slice(0, 10);
}

function setActivePreset(presetKey) {
  presetButtons.forEach(btn => {
    btn.classList.toggle("active", btn.dataset.preset === presetKey);
  });
}

function renderDailyChart(dailyRows) {
  const chart = document.querySelector("#daily-chart");
  const tbody = document.querySelector("#daily-body");
  const badge = document.querySelector("#daily-total-badge");
  chart.innerHTML = "";
  tbody.innerHTML = "";

  if (!dailyRows || !dailyRows.length) {
    badge.textContent = "無每日資料";
    chart.textContent = "此區間尚無資料。";
    tbody.innerHTML = '<tr><td colspan="4">此區間無每日統計紀錄。</td></tr>';
    return;
  }

  const totalDailyRev = dailyRows.reduce((acc, r) => acc + Number(r.nightly_revenue || 0), 0);
  const maxRev = Math.max(...dailyRows.map(r => Number(r.nightly_revenue || 0)), 1);
  badge.textContent = `區間 ${dailyRows.length} 天 · 攤提總額 ${fmtMoney(totalDailyRev)}`;

  const showEvery = dailyRows.length > 40 ? 7 : dailyRows.length > 18 ? 5 : dailyRows.length > 10 ? 2 : 1;

  dailyRows.forEach((row, idx) => {
    const rev = Number(row.nightly_revenue || 0);
    const pct = rev > 0 ? Math.max(6, Math.round((rev / maxRev) * 100)) : 0;

    const col = document.createElement("div");
    col.className = "chart-col";
    col.title = `${row.date}\n攤提營收：${fmtMoney(rev)}\n入住間數：${row.occupied_rooms} 間\n新入住訂單：${row.new_bookings} 筆`;

    const barWrap = document.createElement("div");
    barWrap.className = "chart-bar-wrap";
    const bar = document.createElement("div");
    bar.className = rev > 0 ? "chart-bar" : "chart-bar empty";
    bar.style.height = rev > 0 ? `${pct}%` : "2px";
    barWrap.append(bar);

    const lbl = document.createElement("span");
    lbl.className = "chart-label";
    lbl.textContent = (idx % showEvery === 0 || idx === dailyRows.length - 1) ? row.date.slice(5) : "";

    col.append(barWrap, lbl);
    chart.append(col);
  });

  // 明細表反向排列（最新日期在最上方）
  [...dailyRows].reverse().forEach(row => {
    const tr = document.createElement("tr");
    [
      row.date,
      fmtInt(row.occupied_rooms) + " 間",
      fmtInt(row.new_bookings) + " 筆",
      fmtMoney(row.nightly_revenue),
    ].forEach(val => {
      const td = document.createElement("td");
      td.textContent = val;
      tr.append(td);
    });
    tbody.append(tr);
  });
}

function renderPivotAndRack(pivotRows, rackRows) {
  const pivotBody = document.querySelector("#pivot-body");
  const pivotFoot = document.querySelector("#pivot-foot");
  const rack = document.querySelector("#room-rack");
  pivotBody.innerHTML = "";
  pivotFoot.innerHTML = "";
  rack.innerHTML = "";

  const totals = { total: 0, available: 0, occupied: 0, cleaning: 0, maintenance: 0 };

  for (const row of pivotRows || []) {
    totals.total += row.total_rooms;
    totals.available += row.available_rooms;
    totals.occupied += row.occupied_rooms;
    totals.cleaning += row.cleaning_rooms;
    totals.maintenance += row.maintenance_rooms;

    const tr = document.createElement("tr");
    const floorTd = document.createElement("td");
    floorTd.innerHTML = `<strong>${row.floor}</strong>`;
    tr.append(floorTd);

    const nameTd = document.createElement("td");
    nameTd.textContent = row.type_name;
    tr.append(nameTd);

    const totalTd = document.createElement("td");
    totalTd.textContent = fmtInt(row.total_rooms);
    tr.append(totalTd);

    [
      [row.available_rooms, "st-available"],
      [row.occupied_rooms, "st-occupied"],
      [row.cleaning_rooms, "st-cleaning"],
      [row.maintenance_rooms, "st-maintenance"],
    ].forEach(([cnt, cls]) => {
      const td = document.createElement("td");
      const badge = document.createElement("span");
      badge.className = cnt > 0 ? `count-pill ${cls}` : "count-pill zero";
      badge.textContent = fmtInt(cnt);
      td.append(badge);
      tr.append(td);
    });

    const barTd = document.createElement("td");
    const stack = document.createElement("div");
    stack.className = "stack-bar";
    const denom = Math.max(row.total_rooms, 1);
    [
      [row.available_rooms, "seg-available", "空房可訂"],
      [row.occupied_rooms, "seg-occupied", "已預訂"],
      [row.cleaning_rooms, "seg-cleaning", "清潔中"],
      [row.maintenance_rooms, "seg-maintenance", "維修中"],
    ].forEach(([cnt, cls, label]) => {
      if (cnt > 0) {
        const seg = document.createElement("span");
        seg.className = cls;
        seg.style.width = `${(cnt / denom) * 100}%`;
        seg.title = `${label}：${cnt} 間`;
        stack.append(seg);
      }
    });
    barTd.append(stack);
    tr.append(barTd);
    pivotBody.append(tr);
  }

  if (totals.total > 0) {
    const tr = document.createElement("tr");
    tr.className = "pivot-total-row";
    const stackDenom = totals.total;
    const segs = [
      totals.available ? `<span class="seg-available" style="width:${(totals.available / stackDenom) * 100}%" title="空房可訂：${totals.available} 間"></span>` : "",
      totals.occupied ? `<span class="seg-occupied" style="width:${(totals.occupied / stackDenom) * 100}%" title="已預訂：${totals.occupied} 間"></span>` : "",
      totals.cleaning ? `<span class="seg-cleaning" style="width:${(totals.cleaning / stackDenom) * 100}%" title="清潔中：${totals.cleaning} 間"></span>` : "",
      totals.maintenance ? `<span class="seg-maintenance" style="width:${(totals.maintenance / stackDenom) * 100}%" title="維修中：${totals.maintenance} 間"></span>` : "",
    ].join("");
    tr.innerHTML = `
      <td colspan="2"><strong>全館合計</strong></td>
      <td><strong>${totals.total}</strong></td>
      <td><strong>${totals.available}</strong></td>
      <td><strong>${totals.occupied}</strong></td>
      <td><strong>${totals.cleaning}</strong></td>
      <td><strong>${totals.maintenance}</strong></td>
      <td><div class="stack-bar">${segs}</div></td>
    `;
    pivotFoot.append(tr);
  }

  // 分樓層房態色塊圖（6F → 2F）
  const byFloor = new Map();
  for (const r of rackRows || []) {
    if (!byFloor.has(r.floor)) byFloor.set(r.floor, []);
    byFloor.get(r.floor).push(r);
  }
  const floorsDesc = [...byFloor.keys()].sort((a, b) => parseInt(b, 10) - parseInt(a, 10));
  for (const floor of floorsDesc) {
    const rowEl = document.createElement("div");
    rowEl.className = "rack-floor-row";

    const labelEl = document.createElement("div");
    labelEl.className = "rack-floor-label";
    labelEl.textContent = floor;
    rowEl.append(labelEl);

    const grid = document.createElement("div");
    grid.className = "rack-cards";
    for (const room of byFloor.get(floor)) {
      const meta = STATUS_META[room.effective_status] || STATUS_META.Available;
      const card = document.createElement("div");
      card.className = `rack-card ${meta.cls}`;

      const top = document.createElement("div");
      top.className = "rack-card-top";
      const num = document.createElement("strong");
      num.textContent = room.room_number;
      const pill = document.createElement("span");
      pill.className = "rack-status-text";
      pill.textContent = meta.label;
      top.append(num, pill);

      const typeEl = document.createElement("div");
      typeEl.className = "rack-type";
      typeEl.textContent = `${room.type_name} · ${fmtMoney(room.base_price)}`;

      card.append(top, typeEl);
      if (room.effective_status === "Occupied" && room.check_in_date && room.check_out_date) {
        const stayEl = document.createElement("div");
        stayEl.className = "rack-stay";
        stayEl.textContent = `${room.check_in_date.slice(5)} ～ ${room.check_out_date.slice(5)}（${room.reservation_status}）`;
        card.append(stayEl);
      }
      grid.append(card);
    }
    rowEl.append(grid);
    rack.append(rowEl);
  }
}

async function loadAnalytics(options = {}) {
  const params = new URLSearchParams();
  const mode = options.range || activeRangeMode;
  if (mode === "all") {
    params.set("range", "all");
  } else {
    params.set("start_date", startInput.value);
    params.set("end_date", endInput.value);
  }
  if (targetDateInput.value) {
    params.set("target_date", targetDateInput.value);
  }

  filterStatus.textContent = "更新統計中…";
  try {
    const res = await fetch("/api/analytics?" + params.toString());
    const data = await res.json();
    if (!res.ok) {
      filterStatus.textContent = data.message || "查詢區間無效。";
      return;
    }

    if (data.filters) {
      if (data.filters.range !== "all") {
        startInput.value = data.filters.start_date;
        endInput.value = data.filters.end_date;
      }
      targetDateInput.value = data.filters.target_date;
      filterStatus.textContent = data.filters.range === "all"
        ? `目前顯示：全部期間訂單統計（每日趨勢展示近區間 ${data.filters.start_date} ～ ${data.filters.end_date}）｜房態日期：${data.filters.target_date}`
        : `目前顯示：${data.filters.start_date} ～ ${data.filters.end_date}｜房態日期：${data.filters.target_date}`;
    }

    const o = data.overall || {};
    document.querySelector("#kpi-orders").textContent = fmtInt(o.active_orders) + " 筆";
    document.querySelector("#kpi-nights").textContent = `合計 ${fmtInt(o.total_nights)} 晚`;
    document.querySelector("#kpi-revenue").textContent = fmtMoney(o.total_revenue);
    document.querySelector("#kpi-avg").textContent = fmtMoney(o.avg_order_amount);
    document.querySelector("#kpi-minmax").textContent = `高 ${fmtMoney(o.max_order_amount)} / 低 ${fmtMoney(o.min_order_amount)}`;
    document.querySelector("#kpi-paid").textContent = fmtMoney(o.paid_revenue);

    renderDailyChart(data.daily_revenue || []);

    const revBody = document.querySelector("#revenue-body");
    revBody.innerHTML = "";
    if (!data.revenue_by_type || !data.revenue_by_type.length) {
      revBody.innerHTML = '<tr><td colspan="8">此區間無有效訂單資料。</td></tr>';
    } else {
      for (const row of data.revenue_by_type) {
        const tr = document.createElement("tr");
        const cells = [
          [row.type_name, ""],
          [fmtInt(row.capacity) + " 人", ""],
          [fmtMoney(row.base_price) + " / 晚", "col-divider-right price-cell"],
          [fmtInt(row.booking_count) + " 筆", ""],
          [fmtInt(row.total_nights) + " 晚", ""],
          [fmtMoney(row.total_revenue), "rev-cell"],
          [fmtMoney(row.avg_order_amount), ""],
          [fmtMoney(row.paid_revenue), ""],
        ];
        for (const [val, cls] of cells) {
          const td = document.createElement("td");
          if (cls) td.className = cls;
          td.textContent = val;
          tr.append(td);
        }
        revBody.append(tr);
      }
    }

    renderPivotAndRack(data.room_pivot || [], data.room_rack || []);

    const ratedBody = document.querySelector("#rated-body");
    ratedBody.innerHTML = "";
    if (!data.top_rated_types || !data.top_rated_types.length) {
      ratedBody.innerHTML = '<tr><td colspan="3">尚無高評價房型紀錄。</td></tr>';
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
  } catch {
    filterStatus.textContent = "無法載入分析資料，請確認資料庫連線。";
    document.querySelector("#revenue-body").innerHTML = '<tr><td colspan="8">無法載入分析資料，請確認資料庫連線。</td></tr>';
  }
}

const today = taipeiTodayIso();
startInput.value = addDays(today, -29);
endInput.value = today;
targetDateInput.value = today;

rangeForm.addEventListener("submit", event => {
  event.preventDefault();
  activeRangeMode = "custom";
  setActivePreset("");
  loadAnalytics({ range: "custom" });
});

presetButtons.forEach(btn => {
  btn.addEventListener("click", () => {
    const preset = btn.dataset.preset;
    setActivePreset(preset);
    if (preset === "all") {
      activeRangeMode = "all";
      loadAnalytics({ range: "all" });
    } else {
      const days = parseInt(preset, 10);
      const t = taipeiTodayIso();
      startInput.value = addDays(t, -(days - 1));
      endInput.value = t;
      activeRangeMode = "custom";
      loadAnalytics({ range: "custom" });
    }
  });
});

targetDateInput.addEventListener("change", () => {
  if (targetDateInput.value) {
    loadAnalytics({ range: activeRangeMode });
  }
});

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
      notice.textContent = `找到 ${body.length} 種符合條件之可訂房型。`;
      for (const r of body) {
        const chip = document.createElement("a");
        chip.className = "avail-chip";
        const q = new URLSearchParams({
          type_id: r.type_id,
          check_in: tester.elements.check_in.value,
          check_out: tester.elements.check_out.value,
          guests: tester.elements.guests.value
        });
        chip.href = "/booking?" + q.toString();
        const strong = document.createElement("strong");
        strong.textContent = r.type_name;
        const meta = document.createElement("span");
        meta.textContent = `可訂 ${r.available_count} 間 · ${r.nights} 晚 ${fmtMoney(r.total_price)} →`;
        chip.append(strong, meta);
        box.append(chip);
      }
    } catch {
      notice.textContent = "連線失敗，請稍後重試。";
    }
  });
}

loadAnalytics({ range: "custom" });
