// 建立 fmtMoney 變數，存放 v => "NT$ " + Number(v || 0).toLocaleString("zh-TW")。
const fmtMoney = v => "NT$ " + Number(v || 0).toLocaleString("zh-TW");
// 建立 fmtInt 變數，存放 v => Number(v || 0).toLocaleString("zh-TW")。
const fmtInt = v => Number(v || 0).toLocaleString("zh-TW");

// 定義房態和畫面顏色的對照。
const STATUS_META = {
  // 提供 Available 欄位： { label: "空房可訂", cls: "st-available" },。
  Available: { label: "空房可訂", cls: "st-available" },
  // 提供 Occupied 欄位： { label: "已預訂／入住", cls: "st-occupied" },。
  Occupied: { label: "已預訂／入住", cls: "st-occupied" },
  // 提供 Cleaning 欄位： { label: "清潔排程", cls: "st-cleaning" },。
  Cleaning: { label: "清潔排程", cls: "st-cleaning" },
  // 提供 Maintenance 欄位： { label: "維修排程", cls: "st-maintenance" },。
  Maintenance: { label: "維修排程", cls: "st-maintenance" },
  // 提供 Inactive 欄位： { label: "暫停開放", cls: "st-maintenance" },。
  Inactive: { label: "暫停開放", cls: "st-maintenance" },
};

// 從網頁取得 rackForm 元素，後面可讀取或更新它。
const rackForm = document.querySelector("#rack-form");
// 建立 ciInput 變數，存放 rackForm.elements.check_in。
const ciInput = rackForm.elements.check_in;
// 建立 coInput 變數，存放 rackForm.elements.check_out。
const coInput = rackForm.elements.check_out;
// 從網頁取得 statusEl 元素，後面可讀取或更新它。
const statusEl = document.querySelector("#rack-status");

// 日期依台灣時區整理。
function taipeiTodayIso() {
  // 回傳結果或提早結束目前的函式：return new Intl.DateTimeFormat("sv-SE", { timeZone: "Asia/Taipei" }).format(new Date(…。
  return new Intl.DateTimeFormat("sv-SE", { timeZone: "Asia/Taipei" }).format(new Date());
}

// 用日期物件建立查詢區間。
function addDays(isoDate, delta) {
  // 建立 d 變數，存放 new Date(isoDate + "T00:00:00Z")。
  const d = new Date(isoDate + "T00:00:00Z");
  // 執行這一步操作或提供參數：d.setUTCDate(d.getUTCDate() + delta);。
  d.setUTCDate(d.getUTCDate() + delta);
  // 回傳結果或提早結束目前的函式：return d.toISOString().slice(0, 10);。
  return d.toISOString().slice(0, 10);
}

// 載入頁面時設定預設查詢日期。
const initDay = taipeiTodayIso();
// 設定表單欄位的值：ciInput.value = initDay;。
ciInput.value = initDay;
// 設定表單欄位的值：coInput.value = addDays(initDay, 1);。
coInput.value = addDays(initDay, 1);

// 調整不合理的日期先後順序。
ciInput.addEventListener("change", () => {
  // 先判斷 (ciInput.value && coInput.value <= ciInput.value) {，符合條件才執行。
  if (ciInput.value && coInput.value <= ciInput.value) {
    // 設定表單欄位的值：coInput.value = addDays(ciInput.value, 1);。
    coInput.value = addDays(ciInput.value, 1);
  }
});

// 將後端資料轉成即時房態畫面。
function renderRack(data) {
  // 建立 查詢條件 變數，存放 data.period。
  const p = data.period;
  // 建立 目前資料 變數，存放 data.summary。
  const s = data.summary;
  // 依後端回傳的資料顯示是否能訂房。
  const bookable = Boolean(p.bookable);

  // 將文字顯示在 statusEl，不當成 HTML 執行。
  statusEl.textContent = bookable
    // 執行這一步操作或提供參數：? `目前顯示：${p.check_in} 至 ${p.check_out}（${p.nights} 晚）｜點選綠色「立即下訂此房」可直接帶入房號與樓層！`。
    ? `目前顯示：${p.check_in} 至 ${p.check_out}（${p.nights} 晚）｜點選綠色「立即下訂此房」可直接帶入房號與樓層！`
    // 執行這一步操作或提供參數：: `目前檢視歷史日期：${p.check_in} 至 ${p.check_out}（歷史日期僅供檢視，不開放下訂）。`;。
    : `目前檢視歷史日期：${p.check_in} 至 ${p.check_out}（歷史日期僅供檢視，不開放下訂）。`;

  // 將文字顯示在 document.querySelector("#kpi-avail")，不當成 HTML 執行。
  document.querySelector("#kpi-avail").textContent = `${fmtInt(s.available_rooms)} 間`;
  // 將文字顯示在 document.querySelector("#kpi-total-cap")，不當成 HTML 執行。
  document.querySelector("#kpi-total-cap").textContent = `目前可容納約 ${fmtInt(s.available_capacity)} 人`;
  // 將文字顯示在 document.querySelector("#kpi-price-range")，不當成 HTML 執行。
  document.querySelector("#kpi-price-range").textContent = `${fmtMoney(s.min_price)}–${fmtMoney(s.max_price)}`;
  // 將文字顯示在 document.querySelector("#kpi-avg-price")，不當成 HTML 執行。
  document.querySelector("#kpi-avg-price").textContent = `平均每晚 ${fmtMoney(s.avg_price)}`;
  // 將文字顯示在 document.querySelector("#kpi-floors")，不當成 HTML 執行。
  document.querySelector("#kpi-floors").textContent = (data.floors_with_availability || []).map(f => f.floor).join("、") || "目前全滿";
  // 將文字顯示在 document.querySelector("#kpi-total")，不當成 HTML 執行。
  document.querySelector("#kpi-total").textContent = `${fmtInt(s.total_rooms)} 間`;

  // 樞紐分析表
  // 整理房態交叉表。
  const pBody = document.querySelector("#pivot-body");
  // 從網頁取得 pFoot 元素，後面可讀取或更新它。
  const pFoot = document.querySelector("#pivot-foot");
  // 更新 HTML 容器的內容：pBody.innerHTML = "";。
  pBody.innerHTML = "";
  // 更新 HTML 容器的內容：pFoot.innerHTML = "";。
  pFoot.innerHTML = "";
  // 建立 totals 變數，存放 { total: 0, avail: 0, occ: 0, cln: 0, mnt: 0 }。
  const totals = { total: 0, avail: 0, occ: 0, cln: 0, mnt: 0 };

  // 逐一產生每種房型／狀態的資料。
  for (const row of data.room_pivot || []) {
    // 執行這一步操作或提供參數：totals.total += row.total_rooms;。
    totals.total += row.total_rooms;
    // 執行這一步操作或提供參數：totals.avail += row.available_rooms;。
    totals.avail += row.available_rooms;
    // 執行這一步操作或提供參數：totals.occ += row.occupied_rooms;。
    totals.occ += row.occupied_rooms;
    // 執行這一步操作或提供參數：totals.cln += row.cleaning_rooms;。
    totals.cln += row.cleaning_rooms;
    // 執行這一步操作或提供參數：totals.mnt += row.maintenance_rooms;。
    totals.mnt += row.maintenance_rooms;

    // 新建 tr 網頁元素，用來顯示資料。
    const tr = document.createElement("tr");
    // 將元素加入畫面，顯示前面整理的資料。
    tr.append(
      // 執行這一步操作或提供參數：cellWithHtml(`<strong>${row.floor}</strong>`),。
      cellWithHtml(`<strong>${row.floor}</strong>`),
      // 執行這一步操作或提供參數：cellText(row.type_name),。
      cellText(row.type_name),
      // 執行這一步操作或提供參數：cellText(fmtInt(row.total_rooms)),。
      cellText(fmtInt(row.total_rooms)),
      // 執行這一步操作或提供參數：pillCell(row.available_rooms, "st-available"),。
      pillCell(row.available_rooms, "st-available"),
      // 執行這一步操作或提供參數：pillCell(row.occupied_rooms, "st-occupied"),。
      pillCell(row.occupied_rooms, "st-occupied"),
      // 執行這一步操作或提供參數：pillCell(row.cleaning_rooms, "st-cleaning"),。
      pillCell(row.cleaning_rooms, "st-cleaning"),
      // 執行這一步操作或提供參數：pillCell(row.maintenance_rooms, "st-maintenance"),。
      pillCell(row.maintenance_rooms, "st-maintenance"),
    );

    // 新建 barTd 網頁元素，用來顯示資料。
    const barTd = document.createElement("td");
    // 將元素加入畫面，顯示前面整理的資料。
    barTd.append(buildStackBar(row.available_rooms, row.occupied_rooms, row.cleaning_rooms, row.maintenance_rooms, row.total_rooms));
    // 將元素加入畫面，顯示前面整理的資料。
    tr.append(barTd);

    // 新建 actTd 網頁元素，用來顯示資料。
    const actTd = document.createElement("td");
    // 只有可訂且有空房的項目才顯示預訂入口。
    if (bookable && row.available_rooms > 0) {
      // 建立 firstAvail 變數，存放 (data.room_rack || []).find(r => r.type_id === row.type_id && r.effective_status === …。
      const firstAvail = (data.room_rack || []).find(r => r.type_id === row.type_id && r.effective_status === "Available");
      // 新建 link 網頁元素，用來顯示資料。
      const link = document.createElement("a");
      // 執行這一步操作或提供參數：link.className = "rack-book-mini";。
      link.className = "rack-book-mini";
      // 建立 qs 變數，存放 new URLSearchParams({。
      const qs = new URLSearchParams({
        // 提供 房型 ID 欄位： row.type_id,。
        type_id: row.type_id,
        // 提供 房間 ID 欄位： firstAvail ? firstAvail.room_id : "",。
        room_id: firstAvail ? firstAvail.room_id : "",
        // 提供 入住日 欄位： p.check_in,。
        check_in: p.check_in,
        // 提供 退房日 欄位： p.check_out,。
        check_out: p.check_out,
        // 提供 入住人數 欄位： Math.min(2, row.capacity),。
        guests: Math.min(2, row.capacity),
      });
      // 設定使用者點擊後前往的連結。
      link.href = "/booking?" + qs.toString();
      // 將文字顯示在 link，不當成 HTML 執行。
      link.textContent = "立即下訂 →";
      // 將元素加入畫面，顯示前面整理的資料。
      actTd.append(link);
    // 處理前面條件不成立的情況。
    } else {
      // 將文字顯示在 actTd，不當成 HTML 執行。
      actTd.textContent = bookable ? "已滿／排程中" : "歷史檢視";
      // 執行這一步操作或提供參數：actTd.className = "muted-note";。
      actTd.className = "muted-note";
    }
    // 將元素加入畫面，顯示前面整理的資料。
    tr.append(actTd);
    // 將元素加入畫面，顯示前面整理的資料。
    pBody.append(tr);
  }

  // 顯示交叉表加總。
  if (totals.total > 0) {
    // 新建 tr 網頁元素，用來顯示資料。
    const tr = document.createElement("tr");
    // 執行這一步操作或提供參數：tr.className = "pivot-total-row";。
    tr.className = "pivot-total-row";
    // 將元素加入畫面，顯示前面整理的資料。
    tr.append(
      // 執行這一步操作或提供參數：Object.assign(cellWithHtml("<strong>全館合計</strong>"), { colSpan: 2 }),。
      Object.assign(cellWithHtml("<strong>全館合計</strong>"), { colSpan: 2 }),
      // 執行這一步操作或提供參數：cellWithHtml(`<strong>${totals.total}</strong>`),。
      cellWithHtml(`<strong>${totals.total}</strong>`),
      // 執行這一步操作或提供參數：cellWithHtml(`<strong>${totals.avail}</strong>`),。
      cellWithHtml(`<strong>${totals.avail}</strong>`),
      // 執行這一步操作或提供參數：cellWithHtml(`<strong>${totals.occ}</strong>`),。
      cellWithHtml(`<strong>${totals.occ}</strong>`),
      // 執行這一步操作或提供參數：cellWithHtml(`<strong>${totals.cln}</strong>`),。
      cellWithHtml(`<strong>${totals.cln}</strong>`),
      // 執行這一步操作或提供參數：cellWithHtml(`<strong>${totals.mnt}</strong>`),。
      cellWithHtml(`<strong>${totals.mnt}</strong>`),
    );
    // 新建 bt 網頁元素，用來顯示資料。
    const bt = document.createElement("td");
    // 將元素加入畫面，顯示前面整理的資料。
    bt.append(buildStackBar(totals.avail, totals.occ, totals.cln, totals.mnt, totals.total));
    // 將元素加入畫面，顯示前面整理的資料。
    tr.append(bt);
    // 新建 ft 網頁元素，用來顯示資料。
    const ft = document.createElement("td");
    // 將文字顯示在 ft，不當成 HTML 執行。
    ft.textContent = "—";
    // 執行這一步操作或提供參數：ft.className = "muted-note";。
    ft.className = "muted-note";
    // 將元素加入畫面，顯示前面整理的資料。
    tr.append(ft);
    // 將元素加入畫面，顯示前面整理的資料。
    pFoot.append(tr);
  }

  // 分樓層實體房態卡片（6F → 2F）
  // 依樓層分組房間。
  const rack = document.querySelector("#room-rack");
  // 更新 HTML 容器的內容：rack.innerHTML = "";。
  rack.innerHTML = "";
  // 建立 byFloor 變數，存放 new Map()。
  const byFloor = new Map();
  // 逐一處理符合迴圈條件的資料：for (const r of data.room_rack || []) {。
  for (const r of data.room_rack || []) {
    // 先判斷 (!byFloor.has(r.floor)) byFloor.set(r.floor, []);，符合條件才執行。
    if (!byFloor.has(r.floor)) byFloor.set(r.floor, []);
    // 執行這一步操作或提供參數：byFloor.get(r.floor).push(r);。
    byFloor.get(r.floor).push(r);
  }
  // 依房號／樓層排序，使畫面更容易閱讀。
  const floors = [...byFloor.keys()].sort((a, b) => parseInt(b, 10) - parseInt(a, 10));
  // 逐一處理符合迴圈條件的資料：for (const floor of floors) {。
  for (const floor of floors) {
    // 新建 rowEl 網頁元素，用來顯示資料。
    const rowEl = document.createElement("div");
    // 執行這一步操作或提供參數：rowEl.className = "rack-floor-row";。
    rowEl.className = "rack-floor-row";
    // 新建 lbl 網頁元素，用來顯示資料。
    const lbl = document.createElement("div");
    // 執行這一步操作或提供參數：lbl.className = "rack-floor-label";。
    lbl.className = "rack-floor-label";
    // 將文字顯示在 lbl，不當成 HTML 執行。
    lbl.textContent = floor;
    // 將元素加入畫面，顯示前面整理的資料。
    rowEl.append(lbl);

    // 新建 grid 網頁元素，用來顯示資料。
    const grid = document.createElement("div");
    // 執行這一步操作或提供參數：grid.className = "rack-cards";。
    grid.className = "rack-cards";
    // 建立每間房的狀態卡片。
    for (const room of byFloor.get(floor)) {
      // 建立 meta 變數，存放 STATUS_META[room.effective_status] || STATUS_META.Available。
      const meta = STATUS_META[room.effective_status] || STATUS_META.Available;
      // 新建 卡片 網頁元素，用來顯示資料。
      const card = document.createElement("div");
      // 執行這一步操作或提供參數：card.className = `rack-card ${meta.cls}`;。
      card.className = `rack-card ${meta.cls}`;

      // 新建 top 網頁元素，用來顯示資料。
      const top = document.createElement("div");
      // 執行這一步操作或提供參數：top.className = "rack-card-top";。
      top.className = "rack-card-top";
      // 將元素加入畫面，顯示前面整理的資料。
      top.append(element("strong", room.room_number), element("span", meta.label, "rack-status-text"));

      // 新建 typeEl 網頁元素，用來顯示資料。
      const typeEl = element("div", `${room.type_name} · ${fmtMoney(room.base_price)}`, "rack-type");
      // 將元素加入畫面，顯示前面整理的資料。
      card.append(top, typeEl);

      // 補充房態及占用情況。
      if (room.effective_status === "Occupied" && room.check_in_date) {
        // 將元素加入畫面，顯示前面整理的資料。
        card.append(element("div", `已訂：${room.check_in_date.slice(5)} ～ ${room.check_out_date.slice(5)}`, "rack-stay"));
      // 前面的條件不成立時繼續判斷：} else if ((room.effective_status === "Cleaning" || room.effective_status === "Mainte…。
      } else if ((room.effective_status === "Cleaning" || room.effective_status === "Maintenance") && room.block_start_date) {
        // 將元素加入畫面，顯示前面整理的資料。
        card.append(element("div", `${room.block_start_date.slice(5)} ～ ${room.block_end_date.slice(5)} · ${room.block_reason || ""}`, "rack-stay"));
      // 前面的條件不成立時繼續判斷：} else if (room.effective_status === "Available") {。
      } else if (room.effective_status === "Available") {
        // 新建 actions 網頁元素，用來顯示資料。
        const actions = document.createElement("div");
        // 執行這一步操作或提供參數：actions.className = "rack-actions";。
        actions.className = "rack-actions";
        // 將可訂房間連接到訂房頁。
        if (bookable) {
          // 新建 按鈕 網頁元素，用來顯示資料。
          const btn = document.createElement("a");
          // 執行這一步操作或提供參數：btn.className = "rack-book-btn";。
          btn.className = "rack-book-btn";
          // 建立 qs 變數，存放 new URLSearchParams({。
          const qs = new URLSearchParams({
            // 提供 房型 ID 欄位： room.type_id,。
            type_id: room.type_id,
            // 提供 房間 ID 欄位： room.room_id,。
            room_id: room.room_id,
            // 提供 入住日 欄位： p.check_in,。
            check_in: p.check_in,
            // 提供 退房日 欄位： p.check_out,。
            check_out: p.check_out,
            // 提供 入住人數 欄位： Math.min(2, room.capacity),。
            guests: Math.min(2, room.capacity),
          });
          // 設定使用者點擊後前往的連結。
          btn.href = "/booking?" + qs.toString();
          // 將文字顯示在 按鈕，不當成 HTML 執行。
          btn.textContent = "立即下訂此房";
          // 將元素加入畫面，顯示前面整理的資料。
          actions.append(btn);
        // 處理前面條件不成立的情況。
        } else {
          // 新建 span 網頁元素，用來顯示資料。
          const span = element("span", "歷史日期不可下訂", "rack-disabled");
          // 將元素加入畫面，顯示前面整理的資料。
          actions.append(span);
        }
        // 產生房型詳細資訊。
        const detail = document.createElement("a");
        // 執行這一步操作或提供參數：detail.className = "rack-detail-link";。
        detail.className = "rack-detail-link";
        // 設定使用者點擊後前往的連結。
        detail.href = `/rooms/${room.type_id}`;
        // 將文字顯示在 detail，不當成 HTML 執行。
        detail.textContent = "介紹";
        // 將元素加入畫面，顯示前面整理的資料。
        actions.append(detail);
        // 將元素加入畫面，顯示前面整理的資料。
        card.append(actions);
      }
      // 將元素加入畫面，顯示前面整理的資料。
      grid.append(card);
    }
    // 將元素加入畫面，顯示前面整理的資料。
    rowEl.append(grid);
    // 將元素加入畫面，顯示前面整理的資料。
    rack.append(rowEl);
  }

  // 高評價房型
  // 呈現後端回傳的評價統計。
  const rBody = document.querySelector("#rated-body");
  // 更新 HTML 容器的內容：rBody.innerHTML = "";。
  rBody.innerHTML = "";
  // 逐一處理符合迴圈條件的資料：for (const row of data.top_rated_types || []) {。
  for (const row of data.top_rated_types || []) {
    // 新建 tr 網頁元素，用來顯示資料。
    const tr = document.createElement("tr");
    // 新建 linkTd 網頁元素，用來顯示資料。
    const linkTd = document.createElement("td");
    // 新建 設施資料 網頁元素，用來顯示資料。
    const a = document.createElement("a");
    // 設定使用者點擊後前往的連結。
    a.href = `/rooms/${row.type_id}`;
    // 執行這一步操作或提供參數：a.className = "text-decoration-underline";。
    a.className = "text-decoration-underline";
    // 將文字顯示在 設施資料，不當成 HTML 執行。
    a.textContent = "查看房型詳情 →";
    // 將元素加入畫面，顯示前面整理的資料。
    linkTd.append(a);
    // 將元素加入畫面，顯示前面整理的資料。
    tr.append(cellText(row.type_name), cellText(`${row.review_count} 則`), cellText(`★ ${Number(row.average_rating).toFixed(2)}`), linkTd);
    // 將元素加入畫面，顯示前面整理的資料。
    rBody.append(tr);
  }
}

// 建立表格文字內容。
function cellText(text) {
  // 新建 td 網頁元素，用來顯示資料。
  const td = document.createElement("td");
  // 將文字顯示在 td，不當成 HTML 執行。
  td.textContent = text;
  // 回傳結果或提早結束目前的函式：return td;。
  return td;
}
// 定義 cellWithHtml 函式，讓這段流程可以被呼叫。
function cellWithHtml(html) {
  // 新建 td 網頁元素，用來顯示資料。
  const td = document.createElement("td");
  // 更新 HTML 容器的內容：td.innerHTML = html;。
  td.innerHTML = html;
  // 回傳結果或提早結束目前的函式：return td;。
  return td;
}
// 將狀態顯示成一致的標籤樣式。
function pillCell(cnt, cls) {
  // 新建 td 網頁元素，用來顯示資料。
  const td = document.createElement("td");
  // 新建 sp 網頁元素，用來顯示資料。
  const sp = document.createElement("span");
  // 執行這一步操作或提供參數：sp.className = cnt > 0 ? `count-pill ${cls}` : "count-pill zero";。
  sp.className = cnt > 0 ? `count-pill ${cls}` : "count-pill zero";
  // 將文字顯示在 sp，不當成 HTML 執行。
  sp.textContent = fmtInt(cnt);
  // 將元素加入畫面，顯示前面整理的資料。
  td.append(sp);
  // 回傳結果或提早結束目前的函式：return td;。
  return td;
}
// 以堆疊圖顯示不同房況比例。
function buildStackBar(av, oc, cl, mn, total) {
  // 新建 wrap 網頁元素，用來顯示資料。
  const wrap = document.createElement("div");
  // 執行這一步操作或提供參數：wrap.className = "stack-bar";。
  wrap.className = "stack-bar";
  // 建立 d 變數，存放 Math.max(total, 1)。
  const d = Math.max(total, 1);
  // 執行這一步操作或提供參數：[。
  [
    // 執行這一步操作或提供參數：[av, "seg-available", "空房可訂"],。
    [av, "seg-available", "空房可訂"],
    // 執行這一步操作或提供參數：[oc, "seg-occupied", "已預訂"],。
    [oc, "seg-occupied", "已預訂"],
    // 執行這一步操作或提供參數：[cl, "seg-cleaning", "清潔排程"],。
    [cl, "seg-cleaning", "清潔排程"],
    // 執行這一步操作或提供參數：[mn, "seg-maintenance", "維修排程"],。
    [mn, "seg-maintenance", "維修排程"],
  // 執行這一步操作或提供參數：].forEach(([c, cls, lbl]) => {。
  ].forEach(([c, cls, lbl]) => {
    // 先判斷 (c > 0) {，符合條件才執行。
    if (c > 0) {
      // 新建 seg 網頁元素，用來顯示資料。
      const seg = document.createElement("span");
      // 執行這一步操作或提供參數：seg.className = cls;。
      seg.className = cls;
      // 執行這一步操作或提供參數：seg.style.width = `${(c / d) * 100}%`;。
      seg.style.width = `${(c / d) * 100}%`;
      // 執行這一步操作或提供參數：seg.title = `${lbl}：${c} 間`;。
      seg.title = `${lbl}：${c} 間`;
      // 將元素加入畫面，顯示前面整理的資料。
      wrap.append(seg);
    }
  });
  // 回傳結果或提早結束目前的函式：return wrap;。
  return wrap;
}

// 呼叫房態 API 取得日期區間內的最新資料。
async function loadRack() {
  // 將文字顯示在 statusEl，不當成 HTML 執行。
  statusEl.textContent = "查詢房態中…";
  // 建立 qs 變數，存放 new URLSearchParams({ check_in: ciInput.value, check_out: coInput.value })。
  const qs = new URLSearchParams({ check_in: ciInput.value, check_out: coInput.value });
  // 嘗試執行可能失敗的操作。
  try {
    // 向後端 API 發送 HTTP 請求，取得 res。
    const res = await fetch("/api/availability?" + qs.toString(), { cache: "no-store" });
    // 把 HTTP 回應解析為 JSON，供網頁使用。
    const data = await res.json();
    // 先判斷 (!res.ok) {，符合條件才執行。
    if (!res.ok) {
      // 將文字顯示在 statusEl，不當成 HTML 執行。
      statusEl.textContent = data.message || "查詢失敗。";
      // 回傳結果或提早結束目前的函式：return;。
      return;
    }
    // 執行這一步操作或提供參數：renderRack(data);。
    renderRack(data);
  // 捕捉錯誤，讓網頁可以顯示失敗原因。
  } catch {
    // 將文字顯示在 statusEl，不當成 HTML 執行。
    statusEl.textContent = "暫時無法載入即時房態。";
  }
}

// 日期條件修改時重新查詢後端。
rackForm.addEventListener("submit", e => {
  // 取消表單原本的送出行為，改由 JavaScript 呼叫 API。
  e.preventDefault();
  // 執行這一步操作或提供參數：loadRack();。
  loadRack();
});

// 執行這一步操作或提供參數：loadRack();。
loadRack();
