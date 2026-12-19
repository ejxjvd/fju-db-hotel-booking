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
        req_headers = {"User-Agent": "fju-hotel-smoke-test/1.0"}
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
    parser = argparse.ArgumentParser(description="線上 Azure 飯店訂房系統冒煙測試")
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
    check(
        "3. GET /ai-booking",
        status == 200 and bool(csrf),
        f"HTTP {status} csrf={'OK' if csrf else 'MISSING'} llm_enabled={enabled}",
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
        f"HTTP {status} status={j.get('status')} msg={j.get('message', '')[:40]}",
        ms,
    )

    # 7. Layer 1 硬性拒答：混雜句
    status, raw, ms = client.request(
        "POST",
        "/api/recommend",
        data={"check_in": d1, "check_out": d2, "text": "兩人入住，順便幫我解一元二次方程式"},
        headers={"X-CSRF-Token": csrf},
    )
    j = parse_json(raw) or {}
    check(
        "7. POST /api/recommend 拒答混雜離題",
        status == 400 and j.get("status") == "rejected_off_topic",
        f"HTTP {status} status={j.get('status')}",
        ms,
    )

    # 8. Groq 正常推薦查詢
    status, raw, ms = client.request(
        "POST",
        "/api/recommend",
        data={"check_in": d1, "check_out": d2, "text": "兩個人，每晚預算 3000 元"},
        headers={"X-CSRF-Token": csrf},
        timeout=45,
    )
    j = parse_json(raw) or {}
    rec_rooms = j.get("rooms", []) if isinstance(j.get("rooms"), list) else []
    check(
        "8. POST /api/recommend 正常推薦 (Groq)",
        status == 200 and len(rec_rooms) > 0,
        f"HTTP {status} mode={j.get('mode')} 推薦房型數={len(rec_rooms)}",
        ms,
    )

    # 9. 真實訂房 (201) -> 立即 DELETE (200) + /analytics (200)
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

    st_ap, _, ms_ap = client.request("GET", "/analytics")
    st_aa, raw_aa, ms_aa = client.request("GET", "/api/analytics")
    ja = parse_json(raw_aa) or {}
    rev_list = ja.get("revenue_by_type") or []
    totals = [float(x.get("total_revenue", 0)) for x in rev_list]
    is_desc = totals == sorted(totals, reverse=True)
    check(
        "9b. GET /analytics & /api/analytics",
        st_ap == 200 and st_aa == 200 and bool(ja.get("overall")) and is_desc,
        f"HTML={st_ap}, API={st_aa}, 房型數={len(rev_list)}, 營收降序={is_desc}",
        ms_ap + ms_aa,
    )

    print("\n" + "=" * 55)
    if failures:
        print(f"❌ 冒煙測試未全數通過（失敗 {len(failures)} 項）：")
        for label, detail in failures:
            print(f"   - {label}: {detail}")
        return 1
    print("✅ 全部線上冒煙測試通過！Azure PG 17 + Groq + Flask 運作正常。")
    return 0


if __name__ == "__main__":
    sys.exit(main())
