const fmtMoney = v => "NT$ " + Number(v || 0).toLocaleString("zh-TW");
const fmtInt = v => Number(v || 0).toLocaleString("zh-TW");

const STATUS_META = {
  Available: { label: "空房可訂", cls: "st-available" },
  Occupied: { label: "已預訂／入住", cls: "st-occupied" },
  Cleaning: { label: "清潔排程", cls: "st-cleaning" },
  Maintenance: { label: "維修排程", cls: "st-maintenance" },
  Inactive: { label: "暫停開放", cls: "st-maintenance" },
};

const rackForm = document.querySelector("#rack-form");
const ciInput = rackForm.elements.check_in;
const coInput = rackForm.elements.check_out;
const statusEl = document.querySelector("#rack-status");

function taipeiTodayIso() {
  return new Intl.DateTimeFormat("sv-SE", { timeZone: "Asia/Taipei" }).format(new Date());
}

function addDays(isoDate, delta) {
  const d = new Date(isoDate + "T00:00:00Z");
  d.setUTCDate(d.getUTCDate() + delta);
  return d.toISOString().slice(0, 10);
}

const initDay = taipeiTodayIso();
ciInput.value = initDay;
coInput.value = addDays(initDay, 1);

ciInput.addEventListener("change", () => {
  if (ciInput.value && coInput.value <= ciInput.value) {
    coInput.value = addDays(ciInput.value, 1);
  }
});

function renderRack(data) {
  const p = data.period;
  const s = data.summary;
  const bookable = Boolean(p.bookable);

  statusEl.textContent = bookable
    ? `目前顯示：${p.check_in} 至 ${p.check_out}（${p.nights} 晚）｜點選綠色「立即下訂此房」可直接帶入房號與樓層！`
    : `目前檢視歷史日期：${p.check_in} 至 ${p.check_out}（歷史日期僅供檢視，不開放下訂）。`;

  document.querySelector("#kpi-avail").textContent = `${fmtInt(s.available_rooms)} 間`;
  document.querySelector("#kpi-total-cap").textContent = `目前可容納約 ${fmtInt(s.available_capacity)} 人`;
  document.querySelector("#kpi-price-range").textContent = `${fmtMoney(s.min_price)}–${fmtMoney(s.max_price)}`;
  document.querySelector("#kpi-avg-price").textContent = `平均每晚 ${fmtMoney(s.avg_price)}`;
  document.querySelector("#kpi-floors").textContent = (data.floors_with_availability || []).map(f => f.floor).join("、") || "目前全滿";
  document.querySelector("#kpi-total").textContent = `${fmtInt(s.total_rooms)} 間`;

  // 樞紐分析表
  const pBody = document.querySelector("#pivot-body");
  const pFoot = document.querySelector("#pivot-foot");
  pBody.innerHTML = "";
  pFoot.innerHTML = "";
  const totals = { total: 0, avail: 0, occ: 0, cln: 0, mnt: 0 };

  for (const row of data.room_pivot || []) {
    totals.total += row.total_rooms;
    totals.avail += row.available_rooms;
    totals.occ += row.occupied_rooms;
    totals.cln += row.cleaning_rooms;
    totals.mnt += row.maintenance_rooms;

    const tr = document.createElement("tr");
    tr.append(
      cellWithHtml(`<strong>${row.floor}</strong>`),
      cellText(row.type_name),
      cellText(fmtInt(row.total_rooms)),
      pillCell(row.available_rooms, "st-available"),
      pillCell(row.occupied_rooms, "st-occupied"),
      pillCell(row.cleaning_rooms, "st-cleaning"),
      pillCell(row.maintenance_rooms, "st-maintenance"),
    );

    const barTd = document.createElement("td");
    barTd.append(buildStackBar(row.available_rooms, row.occupied_rooms, row.cleaning_rooms, row.maintenance_rooms, row.total_rooms));
    tr.append(barTd);

    const actTd = document.createElement("td");
    if (bookable && row.available_rooms > 0) {
      const firstAvail = (data.room_rack || []).find(r => r.type_id === row.type_id && r.effective_status === "Available");
      const link = document.createElement("a");
      link.className = "rack-book-mini";
      const qs = new URLSearchParams({
        type_id: row.type_id,
        room_id: firstAvail ? firstAvail.room_id : "",
        check_in: p.check_in,
        check_out: p.check_out,
        guests: Math.min(2, row.capacity),
      });
      link.href = "/booking?" + qs.toString();
      link.textContent = "立即下訂 →";
      actTd.append(link);
    } else {
      actTd.textContent = bookable ? "已滿／排程中" : "歷史檢視";
      actTd.className = "muted-note";
    }
    tr.append(actTd);
    pBody.append(tr);
  }

  if (totals.total > 0) {
    const tr = document.createElement("tr");
    tr.className = "pivot-total-row";
    tr.append(
      Object.assign(cellWithHtml("<strong>全館合計</strong>"), { colSpan: 2 }),
      cellWithHtml(`<strong>${totals.total}</strong>`),
      cellWithHtml(`<strong>${totals.avail}</strong>`),
      cellWithHtml(`<strong>${totals.occ}</strong>`),
      cellWithHtml(`<strong>${totals.cln}</strong>`),
      cellWithHtml(`<strong>${totals.mnt}</strong>`),
    );
    const bt = document.createElement("td");
    bt.append(buildStackBar(totals.avail, totals.occ, totals.cln, totals.mnt, totals.total));
    tr.append(bt);
    const ft = document.createElement("td");
    if (bookable && totals.avail > 0) {
      const firstAny = (data.room_rack || []).find(r => r.effective_status === "Available");
      const a = document.createElement("a");
      a.className = "rack-book-mini solid";
      const qs = new URLSearchParams({
        type_id: firstAny.type_id,
        room_id: firstAny.room_id,
        check_in: p.check_in,
        check_out: p.check_out,
        guests: Math.min(2, firstAny.capacity),
      });
      a.href = "/booking?" + qs.toString();
      a.textContent = "快速下訂空房";
      ft.append(a);
    }
    tr.append(ft);
    pFoot.append(tr);
  }

  // 分樓層實體房態卡片（6F → 2F）
  const rack = document.querySelector("#room-rack");
  rack.innerHTML = "";
  const byFloor = new Map();
  for (const r of data.room_rack || []) {
    if (!byFloor.has(r.floor)) byFloor.set(r.floor, []);
    byFloor.get(r.floor).push(r);
  }
  const floors = [...byFloor.keys()].sort((a, b) => parseInt(b, 10) - parseInt(a, 10));
  for (const floor of floors) {
    const rowEl = document.createElement("div");
    rowEl.className = "rack-floor-row";
    const lbl = document.createElement("div");
    lbl.className = "rack-floor-label";
    lbl.textContent = floor;
    rowEl.append(lbl);

    const grid = document.createElement("div");
    grid.className = "rack-cards";
    for (const room of byFloor.get(floor)) {
      const meta = STATUS_META[room.effective_status] || STATUS_META.Available;
      const card = document.createElement("div");
      card.className = `rack-card ${meta.cls}`;

      const top = document.createElement("div");
      top.className = "rack-card-top";
      top.append(element("strong", room.room_number), element("span", meta.label, "rack-status-text"));

      const typeEl = element("div", `${room.type_name} · ${fmtMoney(room.base_price)}`, "rack-type");
      card.append(top, typeEl);

      if (room.effective_status === "Occupied" && room.check_in_date) {
        card.append(element("div", `已訂：${room.check_in_date.slice(5)} ～ ${room.check_out_date.slice(5)}`, "rack-stay"));
      } else if ((room.effective_status === "Cleaning" || room.effective_status === "Maintenance") && room.block_start_date) {
        card.append(element("div", `${room.block_start_date.slice(5)} ～ ${room.block_end_date.slice(5)} · ${room.block_reason || ""}`, "rack-stay"));
      } else if (room.effective_status === "Available") {
        const actions = document.createElement("div");
        actions.className = "rack-actions";
        if (bookable) {
          const btn = document.createElement("a");
          btn.className = "rack-book-btn";
          const qs = new URLSearchParams({
            type_id: room.type_id,
            room_id: room.room_id,
            check_in: p.check_in,
            check_out: p.check_out,
            guests: Math.min(2, room.capacity),
          });
          btn.href = "/booking?" + qs.toString();
          btn.textContent = "立即下訂此房";
          actions.append(btn);
        } else {
          const span = element("span", "歷史日期不可下訂", "rack-disabled");
          actions.append(span);
        }
        const detail = document.createElement("a");
        detail.className = "rack-detail-link";
        detail.href = `/rooms/${room.type_id}`;
        detail.textContent = "介紹";
        actions.append(detail);
        card.append(actions);
      }
      grid.append(card);
    }
    rowEl.append(grid);
    rack.append(rowEl);
  }

  // 高評價房型
  const rBody = document.querySelector("#rated-body");
  rBody.innerHTML = "";
  for (const row of data.top_rated_types || []) {
    const tr = document.createElement("tr");
    const linkTd = document.createElement("td");
    const a = document.createElement("a");
    a.href = `/rooms/${row.type_id}`;
    a.className = "text-decoration-underline";
    a.textContent = "查看房型詳情 →";
    linkTd.append(a);
    tr.append(cellText(row.type_name), cellText(`${row.review_count} 則`), cellText(`★ ${Number(row.average_rating).toFixed(2)}`), linkTd);
    rBody.append(tr);
  }
}

function cellText(text) {
  const td = document.createElement("td");
  td.textContent = text;
  return td;
}
function cellWithHtml(html) {
  const td = document.createElement("td");
  td.innerHTML = html;
  return td;
}
function pillCell(cnt, cls) {
  const td = document.createElement("td");
  const sp = document.createElement("span");
  sp.className = cnt > 0 ? `count-pill ${cls}` : "count-pill zero";
  sp.textContent = fmtInt(cnt);
  td.append(sp);
  return td;
}
function buildStackBar(av, oc, cl, mn, total) {
  const wrap = document.createElement("div");
  wrap.className = "stack-bar";
  const d = Math.max(total, 1);
  [
    [av, "seg-available", "空房可訂"],
    [oc, "seg-occupied", "已預訂"],
    [cl, "seg-cleaning", "清潔排程"],
    [mn, "seg-maintenance", "維修排程"],
  ].forEach(([c, cls, lbl]) => {
    if (c > 0) {
      const seg = document.createElement("span");
      seg.className = cls;
      seg.style.width = `${(c / d) * 100}%`;
      seg.title = `${lbl}：${c} 間`;
      wrap.append(seg);
    }
  });
  return wrap;
}

async function loadRack() {
  statusEl.textContent = "查詢房態中…";
  const qs = new URLSearchParams({ check_in: ciInput.value, check_out: coInput.value });
  try {
    const res = await fetch("/api/availability?" + qs.toString(), { cache: "no-store" });
    const data = await res.json();
    if (!res.ok) {
      statusEl.textContent = data.message || "查詢失敗。";
      return;
    }
    renderRack(data);
  } catch {
    statusEl.textContent = "暫時無法載入即時房態。";
  }
}

rackForm.addEventListener("submit", e => {
  e.preventDefault();
  loadRack();
});

loadRack();
