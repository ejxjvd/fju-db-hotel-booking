"""對已上線之 Azure App Service 執行真實端對端冒煙測試（純標準函式庫）。

使用方式：
    python scripts\\smoke_test_live.py
    python scripts\\smoke_test_live.py --base-url https://fju-hotelrv-e4gvg5d2cphhdyc2.japaneast-01.azurewebsites.net
"""
import argparse
from datetime import date, timedelta
import http.cookiejar
import json
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
import uuid


class LiveClient:
    def __init__(self, base_url: str):
        self.base_url = base_url.rstrip("/")
        self.jar = http.cookiejar.CookieJar()
        self.opener = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(self.jar))

    def request(self, method: str, path: str, data=None, headers=None, timeout: int = 30):
        url = self.base_url + path
        req_headers = {"User-Agent": "fju-hotel-smoke-test/2.0"}
        if headers:
            req_headers.update(headers)
        body = None
        if data is not None:
            body = json.dumps(data).encode("utf-8")
            req_headers.setdefault("Content-Type", "application/json")
        req = urllib.request.Request(url, data=body, headers=req_headers, method=method)
        t0 = time.perf_counter()
        try:
            with self.opener.open(req, timeout=timeout) as resp:
                raw = resp.read().decode("utf-8", errors="replace")
                return resp.status, raw, (time.perf_counter() - t0) * 1000
        except urllib.error.HTTPError as err:
            raw = err.read().decode("utf-8", errors="replace")
            return err.code, raw, (time.perf_counter() - t0) * 1000


def parse_json(raw: str):
    try:
        return json.loads(raw)
    except Exception:
        return None


def main() -> int:
    parser = argparse.ArgumentParser(description="線上 Azure 飯店訂房系統冒煙測試 V2")
    parser.add_argument(
        "--base-url",
        default="https://fju-hotelrv-e4gvg5d2cphhdyc2.japaneast-01.azurewebsites.net",
    )
    args = parser.parse_args()

    client = LiveClient(args.base_url)
    failures = []

    def check(label: str, ok: bool, detail: str, ms: float):
        mark = "PASS" if ok else "FAIL"
        print(f"[{mark}] {label} ({ms:.0f} ms) — {detail}")
        if not ok:
            failures.append((label, detail))

    print(f"開始執行線上冒煙測試：{args.base_url}\n")

    # 1. /api/health
    status, raw, ms = client.request("GET", "/api/health")
    j = parse_json(raw) or {}
    check("1. GET /api/health", status == 200 and j.get("status") == "ok", f"HTTP {status} {j}", ms)

    # 2. /
    status, raw, ms = client.request("GET", "/")
    check("2. GET / (首頁)", status == 200 and len(raw) > 500, f"HTTP {status} len={len(raw)}", ms)

    # 3. /ai-booking (取得 CSRF 與 Groq 啟用狀態)
    status, raw, ms = client.request("GET", "/ai-booking")
    csrf_m = re.search(r'data-csrf="([^"]+)"', raw)
    en_m = re.search(r'data-enabled="([^"]+)"', raw)
    csrf = csrf_m.group(1) if csrf_m else ""
    enabled = en_m.group(1) if en_m else "unknown"
    has_active_model = "openai/gpt-oss-120b" in raw or enabled == "no"
    check(
        "3. GET /ai-booking",
        status == 200 and bool(csrf) and has_active_model,
        f"HTTP {status} csrf={'OK' if csrf else 'MISSING'} llm_enabled={enabled} model_ok={has_active_model}",
        ms,
    )

    # 4. 確認假模擬付款路由已徹底下架 (方案 B -> 404)
    st_p, _, ms_p = client.request("GET", "/payment?reservation_id=1")
    st_api, _, ms_a = client.request(
        "POST", "/api/payments", data={"reservation_id": 1, "payment_method": "Cash"}
    )
    check(
        "4. 方案 B 停用假付款路由",
        st_p == 404 and st_api == 404,
        f"GET /payment={st_p}, POST /api/payments={st_api}（預期皆 404）",
        ms_p + ms_a,
    )

    # 5. /api/rooms/search (+30 ~ +32 days, 2 guests)
    d1 = (date.today() + timedelta(days=30)).isoformat()
    d2 = (date.today() + timedelta(days=32)).isoformat()
    qs = urllib.parse.urlencode({"check_in": d1, "check_out": d2, "guests": 2})
    status, raw, ms = client.request("GET", f"/api/rooms/search?{qs}")
    rooms = parse_json(raw) if isinstance(parse_json(raw), list) else []
    check(
        "5. GET /api/rooms/search (空房函式)",
        status == 200 and len(rooms) > 0,
        f"HTTP {status} 可訂房型數={len(rooms)}",
        ms,
    )

    # 6. Layer 1 硬性拒答：「解釋一元二次方程式」
    status, raw, ms = client.request(
        "POST",
        "/api/recommend",
        data={"check_in": d1, "check_out": d2, "text": "解釋一元二次方程式"},
        headers={"X-CSRF-Token": csrf},
    )
    j = parse_json(raw) or {}
    check(
        "6. POST /api/recommend 拒答純數學題",
        status == 400 and j.get("status") == "rejected_off_topic",
        f"HTTP {status} status={j.get('status')}",
        ms,
    )

    # 7. 彈性需求解析：「一人住兩晚，希望便宜」（即使輸入只選 1 晚也自動同步）
    d1_short = (date.today() + timedelta(days=35)).isoformat()
    d2_short = (date.today() + timedelta(days=36)).isoformat()
    status, raw, ms = client.request(
        "POST",
        "/api/recommend",
        data={"check_in": d1_short, "check_out": d2_short, "text": "一人住兩晚，希望便宜"},
        headers={"X-CSRF-Token": csrf},
        timeout=45,
    )
    j = parse_json(raw) or {}
    cond = j.get("conditions") or {}
    check(
        "7. POST /api/recommend 自動同步晚數",
        status == 200 and cond.get("nights") == 2 and cond.get("guests") == 1,
        f"HTTP {status} mode={j.get('mode')} guests={cond.get('guests')} nights={cond.get('nights')}",
        ms,
    )

    # 8. 超低預算：「我只有100元」不要求填人數、不回「未呼叫 AI」，改呼叫 Groq 推薦替代空房
    status, raw, ms = client.request(
        "POST",
        "/api/recommend",
        data={"check_in": d1, "check_out": d2, "guests": 2, "text": "我只有100元"},
        headers={"X-CSRF-Token": csrf},
        timeout=45,
    )
    j = parse_json(raw) or {}
    rec_rooms = j.get("rooms", []) if isinstance(j.get("rooms"), list) else []
    msg_8 = j.get("message", "")
    is_real_ai = "Groq API" in (j.get("mode") or "")
    check(
        "8. POST /api/recommend 超低預算替代推薦 (Groq)",
        status == 200 and len(rec_rooms) > 0 and "未呼叫 AI" not in msg_8 and is_real_ai,
        f"HTTP {status} mode={j.get('mode')} 推薦數={len(rec_rooms)} msg={msg_8[:55]}",
        ms,
    )

    # 9. 真實訂房 (201) -> 立即 DELETE (200)
    r1 = (date.today() + timedelta(days=40)).isoformat()
    r2 = (date.today() + timedelta(days=41)).isoformat()
    target_type_id = rooms[0]["type_id"] if rooms else 1
    status_c, raw_c, ms_c = client.request(
        "POST",
        "/api/reservations",
        data={
            "type_id": target_type_id,
            "check_in": r1,
            "check_out": r2,
            "guests": 1,
            "last_name": "測試",
            "first_name": "冒煙",
            "email": "smoke-test@example.invalid",
            "phone": "0912345678",
        },
        headers={"X-CSRF-Token": csrf, "Idempotency-Key": uuid.uuid4().hex},
    )
    jc = parse_json(raw_c) or {}
    rid = jc.get("reservation_id")
    del_ok = False
    del_detail = "跳過（建立未成功）"
    ms_d = 0.0
    if status_c == 201 and rid:
        status_d, raw_d, ms_d = client.request(
            "DELETE",
            f"/api/reservations/{rid}",
            headers={"X-CSRF-Token": csrf},
        )
        jd = parse_json(raw_d) or {}
        del_ok = status_d == 200 and jd.get("deleted_reservation_id") == rid
        del_detail = f"DELETE={status_d} rid={rid}"
    check(
        "9a. 寫入真實訂房並立即 DELETE 釋放",
        status_c == 201 and del_ok,
        f"POST={status_c} rid={rid}, {del_detail}",
        ms_c + ms_d,
    )

    # 9b. /analytics (無數學式) & /api/analytics (每日營收 + 定價分離 + 房態樞紐 + 評論數 >= 20)
    st_ap, raw_ap, ms_ap = client.request("GET", "/analytics")
    st_aa, raw_aa, ms_aa = client.request("GET", "/api/analytics?range=all")
    ja = parse_json(raw_aa) or {}
    no_math = "NOT (existing.check_in_date" not in raw_ap and "空房間判定方法" not in raw_ap
    rev_list = ja.get("revenue_by_type") or []
    daily_list = ja.get("daily_revenue") or []
    pivot_list = ja.get("room_pivot") or []
    rack_list = ja.get("room_rack") or []
    total_reviews = sum(int(x.get("review_count", 0)) for x in (ja.get("top_rated_types") or []))
    has_base_price = bool(rev_list) and all("base_price" in x for x in rev_list)
    check(
        "9b. GET /analytics & /api/analytics V2",
        st_ap == 200 and st_aa == 200 and no_math and has_base_price and len(daily_list) > 0 and len(pivot_list) > 0 and len(rack_list) == 14,
        f"HTML={st_ap} no_math={no_math} base_price={has_base_price} daily={len(daily_list)} pivot={len(pivot_list)} rack={len(rack_list)} top_reviews={total_reviews}",
        ms_ap + ms_aa,
    )

    # 9c. 評論數 API 核對 (>= 20)
    st_rv, raw_rv, ms_rv = client.request("GET", "/api/reviews")
    jrv = parse_json(raw_rv) or {}
    rv_count = len(jrv.get("reviews") or []) if isinstance(jrv, dict) else (len(jrv) if isinstance(jrv, list) else 0)
    check(
        "9c. GET /api/reviews 評論數量擴充",
        st_rv == 200 and rv_count >= 20,
        f"HTTP {st_rv} reviews={rv_count}",
        ms_rv,
    )

    print("\n" + "=" * 60)
    if failures:
        print(f"❌ 冒煙測試未全數通過（失敗 {len(failures)} 項）：")
        for label, detail in failures:
            print(f"   - {label}: {detail}")
        return 1
    print("✅ 全部線上冒煙測試通過！Azure PG 17 + Groq (gpt-oss-120b) + Flask V2 運作正常。")
    return 0


if __name__ == "__main__":
    sys.exit(main())
