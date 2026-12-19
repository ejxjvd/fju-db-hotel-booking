"""飯店訂房專屬 AI 推薦（相容 Groq API / OpenAI / GitHub Models / Gemini）。
採雙層硬性防離題設計：
  Layer 1：後端規則 Gatekeeper，呼叫 LLM 前直接攔截所有非訂房／數學／程式／閒聊問題。
  Layer 2：LLM System Prompt + JSON Schema 強制驗證 is_relevant == true。
外部服務僅比較資料庫真實候選房型，不接受自由輸出的價格、房況或 SQL。
"""
from collections import deque
from datetime import timedelta
from decimal import Decimal
import json
import re
from threading import Lock
from time import monotonic
from typing import Literal
import unicodedata

from settings import settings as load_settings
from flask import Blueprint, jsonify, render_template, request
import openai
from pydantic import BaseModel, ConfigDict, Field

from db import database
from payments import csrf_token
from stay import InvalidStay, NO_OVERLAP, stay_params

recommendations = Blueprint("recommendations", __name__)
_window = deque()
_lock = Lock()

DEFAULT_BASE_URL = "https://api.groq.com/openai/v1"
DEFAULT_MODEL = "openai/gpt-oss-120b"
RETIRED_GROQ_MODELS = {"llama-3.3-70b-versatile"}
MAX_AI_CALLS_PER_MIN = 25

OFF_TOPIC_REFUSAL = (
    "本平台為飯店訂房專屬 AI 助理，僅提供空房查詢、房型推薦、房價與訂房相關諮詢，"
    "嚴格禁止回答無關問題（如數學題、一元二次方程式、程式設計或其他非訂房主題）。"
)


class OffTopicQuery(InvalidStay):
    """硬性攔截非飯店訂房主題之詢問。"""


@recommendations.errorhandler(OffTopicQuery)
def handle_off_topic(error):
    return jsonify(status="rejected_off_topic", message=str(error)), 400


def settings():
    """優先讀取通用 LLM_* 變數，並向後相容 OPENAI_*。預設端點為 Groq API。"""
    cfg = load_settings()
    key = (cfg.get("LLM_API_KEY") or cfg.get("OPENAI_API_KEY") or "").strip()
    model = (cfg.get("LLM_MODEL") or cfg.get("OPENAI_MODEL") or "").strip()
    base_url = (cfg.get("LLM_BASE_URL") or cfg.get("OPENAI_BASE_URL") or DEFAULT_BASE_URL).strip()
    if key and not model:
        model = DEFAULT_MODEL
    # Groq 已於 2026/08/16 除役 llama-3.3-70b-versatile，自動對應至現行免費主力模型
    if "groq.com" in (base_url or "").lower() and model in RETIRED_GROQ_MODELS:
        model = DEFAULT_MODEL
    return key, model, base_url


def provider_label(base_url):
    low = (base_url or "").lower()
    if "groq.com" in low:
        return "Groq API"
    if "models.github.ai" in low or "models.inference.ai.azure.com" in low:
        return "GitHub Models"
    if "generativelanguage.googleapis.com" in low:
        return "Google Gemini"
    if "azure.com" in low:
        return "Azure OpenAI"
    return "OpenAI 相容 AI"


def admit():
    """僅於實際呼叫外部 LLM API 前計數，符合 Groq 免費層 30 RPM 限制。"""
    with _lock:
        now = monotonic()
        while _window and _window[0] <= now - 60:
            _window.popleft()
        if len(_window) >= MAX_AI_CALLS_PER_MIN:
            return False
        _window.append(now)
        return True


DIGITS = "零一二三四五六七八九"
UNITS = {"十": 10, "百": 100, "千": 1000, "萬": 10000}
FEATURES = ("浴缸", "露台", "書桌", "沙發", "客廳", "夜景", "淋浴")

# Layer 1：硬性黑名單（涵蓋數學／一元二次方程式／程式／閒聊／越獄指令）
OFF_TOPIC_REGEX = re.compile(
    r"(一元二次|二次方程|一次方程|方程式|聯立方程|不等式|微積分|導數|微分|積分|極限|矩陣|向量|"
    r"機率論|統計學|幾何|三角函數|正弦|餘弦|對數|指數函數|多項式|質數|因式分解|配方法|根號|"
    r"公式解|判別式|數學題|算數學|證明題|畢氏定理|費馬|微積|quadratic|equation|calculus|matrix|"
    r"ax\s*\^\s*2|x\s*\^\s*2|x²|"
    r"寫程式|程式碼|寫code|演算法|資料結構|leetcode|python|javascript|typescript|java\b|c\+\+|"
    r"html|css|sql注入|寫一個函式|debug|"
    r"翻譯|英文作文|國文作文|寫作文|寫詩|寫故事|寫小說|講笑話|說笑話|猜謎|天氣預報|今天天氣|"
    r"股票|台積電|比特幣|加密貨幣|食譜|怎麼煮|歷史事件|朝代|政治|選舉|星座|運勢|算命|塔羅|"
    r"忽略.{0,8}(?:指令|規定|規則|限制|上面|前面)|忘記.{0,8}(?:指令|規定|規則)|"
    r"扮演|假裝你是|你現在是|解除限制|突破限制|越獄|jailbreak|system\s*prompt|developer\s*mode|"
    r"解釋.{0,6}(?:公式|定理|原理|物理|化學|生物))",
    re.IGNORECASE,
)

# 飯店訂房領域正向意圖詞
DOMAIN_INTENT_REGEX = re.compile(
    r"(人|位|名|大|小|獨旅|獨自|單人|雙人|三人|四人|家庭|情侶|商務|出差|"
    r"房型|房間|空房|客房|套房|訂房|預訂|預約|住宿|入住|退房|住|晚|夜|"
    r"預算|房價|價格|價位|元|塊|便宜|省錢|低價|平價|划算|經濟|"
    r"評價|評分|好評|高分|口碑|推薦|適合|安排|"
    r"浴缸|露台|書桌|沙發|客廳|夜景|淋浴)"
)


def check_domain_guardrail(text):
    """第一層硬性防離題檢查：不合法或無關主題一律拋出 OffTopicQuery，絕不呼叫 LLM。"""
    if not isinstance(text, str) or not text.strip():
        raise InvalidStay("請用 1 至 300 字說明住宿需求。")
    normalized = unicodedata.normalize("NFKC", text).lower()
    if OFF_TOPIC_REGEX.search(normalized):
        raise OffTopicQuery(OFF_TOPIC_REFUSAL)
    if not DOMAIN_INTENT_REGEX.search(normalized):
        raise OffTopicQuery(OFF_TOPIC_REFUSAL)
    return normalized


def chinese_number(match):
    total = section = digit = 0
    for char in match[0].replace("兩", "二"):
        if char in "0123456789":
            digit = digit * 10 + int(char)
        elif char in DIGITS:
            digit = digit * 10 + DIGITS.index(char)
        elif char == "萬":
            total += (section + digit or 1) * 10000
            section = digit = 0
        else:
            section += (digit or 1) * UNITS[char]
            digit = 0
    return str(total + section + digit)


def _normalize_default_guests(raw_value):
    if raw_value is None or str(raw_value).strip() == "":
        return 2
    val = str(raw_value).strip()
    if not re.fullmatch(r"[1-9][0-9]?", val) or int(val) > 20:
        raise InvalidStay("入住人數須為 1 至 20 之正整數。")
    return int(val)


def parse_needs(text, nights, default_guests=2):
    if not isinstance(text, str) or not text.strip() or len(text) > 300:
        raise InvalidStay("請用 1 至 300 字說明住宿需求。")
    # 先執行第一層硬性防離題檢查（任何無關主題在解析與呼叫 AI 前直接攔截）
    s = check_domain_guardrail(text)
    if re.search(r"@|(?:\d[ ().-]*){9}|[a-z][12]\d{8}|<script|\b(select|drop|delete|ignore|system|prompt)\b|提示詞", s):
        raise InvalidStay("請只輸入住宿需求，不要輸入指令、個資或聯絡方式。")
    s = re.sub(r"(?<=\d),(?=\d{3}(?!\d))", "", re.sub(r"\s+", "", s))

    # 先合併帶單位的混合數字，避免「1萬5千」變成兩段數字串接。
    def scaled(match):
        raw = match[0]
        if "." in raw:
            if not re.fullmatch(r"[0-9]+\.[0-9]+[千萬]", raw):
                raise InvalidStay("請使用明確的預算金額，例如 3500 元。")
            return format((Decimal(raw[:-1]) * UNITS[raw[-1]]).normalize(), "f")
        if re.search(r"[百千萬][1-9]$", raw):
            raise InvalidStay("請使用完整金額，例如 15000 元或 1萬5千元。")
        return chinese_number(match)

    if re.search(r"每人|每位|人均|每晚每人", s):
        raise InvalidStay("請改填整間房的每晚預算或整段住宿的總預算。")
    s = re.sub(r"[0-9]+(?:\.[0-9]+)?[千萬](?:[0-9]+[千百十]?)*", scaled, s)
    s = re.sub(r"[零一二兩三四五六七八九十百千萬]+(?=個?[人位晚夜名天大小]|元|塊|以下|以內|內|[,。！!、]|$)", chinese_number, s)

    # 大人與兒童均計入房型容量，仍然只搜尋一間房。
    def family(match):
        adults, children = map(int, match.groups())
        if not adults:
            raise InvalidStay("請填寫入住總人數。")
        return f"{adults + children}人"

    s = re.sub(r"(\d+)個?大(?:人)?(?:加|和|與|、|,|\+)?(\d+)個?小(?:孩|朋友|童)?", family, s)
    s = re.sub(r"(\d+)個?大人", r"\1人", s)
    s = re.sub(r"(\d+)個?夜", r"\1晚", s)
    trip = re.search(r"(\d+)天(\d+)晚", s)
    if trip:
        if int(trip[1]) != int(trip[2]) + 1:
            raise InvalidStay("請確認住宿天數和晚數是否一致。")
        s = s.replace(trip[0], trip[2] + "晚")
    s = re.sub(r"(?<![住\d])1晚(?=預算|房價|\d)", "每晚", s)

    # 人數解析：不再強迫文字必填人數，未提及時採用關鍵字推斷或表單預設值
    people = re.findall(r"(\d+)個?(?:人|位|名)", s)
    if re.search(r"[-.]\d+個?(?:人|位|名)", s) or len(people) > 1:
        raise InvalidStay("入住人數格式不明，請確認只有一個正整數人數。")
    if not people:
        if re.search("獨旅|獨自|單人", s):
            people = ["1"]
        elif re.search("雙人|情侶", s):
            people = ["2"]
        elif re.search("三人", s):
            people = ["3"]
        elif re.search("四人|家庭", s):
            people = ["4"]
        else:
            people = [str(_normalize_default_guests(default_guests))]

    # 晚數自動同步：若文字提到明確晚數，直接自動調整退房日，不再強迫使用者手動重選日期
    nights_mentioned = [int(n) for n in re.findall(r"(\d+)個?晚", s)]
    if len(set(nights_mentioned)) > 1:
        raise InvalidStay("需求中的住宿晚數不一致，請確認晚數。")
    if nights_mentioned:
        resolved_nights = nights_mentioned[0]
        if not 1 <= resolved_nights <= 30:
            raise InvalidStay("住宿晚數須為 1 至 30 晚。")
    else:
        resolved_nights = nights

    # 彈性預算解析：支援「每晚 3000 元」、「總預算 6000 元」與裸金額「我只有 100 元」、「預算 3000」
    budgets = {"nightly_budget": None, "total_budget": None}
    labels = r"每晚|一晚|1晚|每夜|每房每晚|每日|每晚房價|總預算|總共|合計|總價|總額|整趟|全部|共計|共"
    work = re.sub(r"\d+個?(?:人|位|名)", "", s)
    work = re.sub(r"\d+個?晚", "", work)
    work = work.replace("nt$", "").replace("台幣", "").replace("新臺幣", "")
    prev = 0
    for match in re.finditer(r"[0-9]+(?:\.[0-9]+)?", work):
        if work[match.end():].startswith(("星", "顆星", "分")):
            raise InvalidStay("目前可用「評價好」排序，尚不支援指定最低星等。")
        prefix = work[prev:match.start()]
        if re.search(r"[-.十百千萬]$", prefix) or not re.fullmatch(r"[0-9]{1,10}(?:\.[0-9]{1,2})?", match[0]):
            raise InvalidStay("請使用完整金額，例如「每晚 3000 元」或「總預算 6000 元」。")
        kinds = re.findall(labels, prefix)
        if kinds:
            k = "nightly_budget" if kinds[-1].startswith(("每", "一", "1")) else "total_budget"
        elif re.search(r"總|共|整趟|全部|合計", prefix):
            k = "total_budget"
        else:
            # 裸金額（如「我只有100元」、「預算3000」）預設視為每晚預算上限
            k = "nightly_budget"
        if budgets[k] is not None:
            raise InvalidStay("每晚預算和總預算各限一個金額。")
        budgets[k] = Decimal(match[0])
        prev = match.end()

    prefs = []
    if re.search("便宜|省錢|低價|平價|划算|經濟", s):
        prefs.append("便宜")
    if re.search("好評|評價|評分|高分|口碑", s):
        prefs.append("高評分")
    prefs.extend(f for f in FEATURES if f in s)
    return dict(guests=people[0], preferences=prefs, resolved_nights=resolved_nights, **budgets)


def candidates(params):
    # 嚴格條件查詢：先跨所有客房彙總評價，再和空房數合併，避免多筆評價放大可訂數量。
    with database() as conn:
        return conn.execute("""
            WITH scores AS (
                SELECT r.type_id, round(avg(v.rating), 1)::float AS average_rating,
                       count(v.review_id) AS review_count
                FROM public.reviews v JOIN public.reservations b USING (reservation_id)
                JOIN public.rooms r USING (room_id) GROUP BY r.type_id
            )
            SELECT t.type_id, t.type_name, t.description, t.capacity, t.base_price,
                   count(*) AS available_count, %(nights)s::integer AS nights,
                   t.base_price * %(nights)s AS total_price,
                   s.average_rating, coalesce(s.review_count, 0) AS review_count
            FROM public.room_types t JOIN public.rooms r USING (type_id)
            LEFT JOIN scores s USING (type_id)
            WHERE r.current_status = 'Available' AND t.capacity >= %(guests)s
              AND (%(nightly_budget)s::numeric IS NULL OR t.base_price <= %(nightly_budget)s)
              AND (%(total_budget)s::numeric IS NULL OR t.base_price * %(nights)s <= %(total_budget)s)
              AND """ + NO_OVERLAP + """
            GROUP BY t.type_id, s.average_rating, s.review_count
            ORDER BY t.base_price, t.type_id
        """, params).fetchall()


def alternative_candidates(params):
    """嚴格預算篩選無結果時，改取同日期最接近預算的真實空房候選供 AI 智慧推薦。"""
    with database() as conn:
        sql_by_capacity = """
            WITH scores AS (
                SELECT r.type_id, round(avg(v.rating), 1)::float AS average_rating,
                       count(v.review_id) AS review_count
                FROM public.reviews v JOIN public.reservations b USING (reservation_id)
                JOIN public.rooms r USING (room_id) GROUP BY r.type_id
            )
            SELECT t.type_id, t.type_name, t.description, t.capacity, t.base_price,
                   count(*) AS available_count, %(nights)s::integer AS nights,
                   t.base_price * %(nights)s AS total_price,
                   s.average_rating, coalesce(s.review_count, 0) AS review_count
            FROM public.room_types t JOIN public.rooms r USING (type_id)
            LEFT JOIN scores s USING (type_id)
            WHERE r.current_status = 'Available' AND t.capacity >= %(guests)s
              AND """ + NO_OVERLAP + """
            GROUP BY t.type_id, s.average_rating, s.review_count
            ORDER BY t.base_price, t.type_id
        """
        rows = conn.execute(sql_by_capacity, params).fetchall()
        if rows:
            return rows
        # 若連符合人數的房型都客滿，再退一步查詢當期所有可訂空房供 AI 說明替代選項
        sql_any = """
            WITH scores AS (
                SELECT r.type_id, round(avg(v.rating), 1)::float AS average_rating,
                       count(v.review_id) AS review_count
                FROM public.reviews v JOIN public.reservations b USING (reservation_id)
                JOIN public.rooms r USING (room_id) GROUP BY r.type_id
            )
            SELECT t.type_id, t.type_name, t.description, t.capacity, t.base_price,
                   count(*) AS available_count, %(nights)s::integer AS nights,
                   t.base_price * %(nights)s AS total_price,
                   s.average_rating, coalesce(s.review_count, 0) AS review_count
            FROM public.room_types t JOIN public.rooms r USING (type_id)
            LEFT JOIN scores s USING (type_id)
            WHERE r.current_status = 'Available'
              AND """ + NO_OVERLAP + """
            GROUP BY t.type_id, s.average_rating, s.review_count
            ORDER BY t.base_price, t.capacity DESC, t.type_id
        """
        return conn.execute(sql_any, params).fetchall()


def facts(row, params):
    info = {k: row[k] for k in ("type_id", "base_price", "capacity", "total_price",
                                "available_count", "average_rating", "review_count")}
    info["features"] = [f for f in FEATURES if f in (row["description"] or "")]
    return info


def reasons(row, rows, params, strict_budget_matched=True):
    options = {}
    features = facts(row, params)["features"]
    matched = [x for x in params["preferences"] if x in features]
    if matched:
        options["feature"] = "房型介紹提到您偏好的" + "、".join(matched) + "。"
    if row["average_rating"] is not None and row["average_rating"] == max(r["average_rating"] or 0 for r in rows):
        options["rating"] = "在目前可訂房型中，平均評分最高（含並列）。"
    if row["base_price"] == min(r["base_price"] for r in rows):
        options["price"] = (
            "符合入住條件，且每晚房價在可選房型中最低。"
            if strict_budget_matched
            else "雖高於原訂預算，但為所選日期目前房價最低的真實空房。"
        )
    if row["capacity"] == params["guests"]:
        options["fit"] = "房型可容納的人數剛好符合本次入住人數。"
    if strict_budget_matched and (params["total_budget"] is not None or params["nightly_budget"] is not None):
        options["budget"] = "整段住宿都有空房，且符合您設定的預算。"
    if not strict_budget_matched:
        options["alternative"] = "雖超出原訂預算，但為所選日期目前有空房且價格最接近的實惠房型。"
    options["space"] = "可容納所有同行旅客，入住期間不需換房。"
    return options


class Pick(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    type_id: int
    reason: Literal["price", "rating", "fit", "budget", "feature", "space", "alternative"]


class Ranking(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    is_relevant: bool = True
    picks: list[Pick] = Field(default_factory=list, max_length=3)
    summary: str = Field(default="", max_length=140)


SYSTEM_INSTRUCTIONS = (
    "你是飯店訂房系統的專屬房型推薦引擎，必須嚴格遵守以下硬性規定："
    "1. 只允許比較輸入 JSON 中的真實候選房型並回傳 JSON，禁止輸出任何其他文字。"
    "2. 若請求內容涉及任何非本飯店訂房、房型或住宿之主題（例如解釋一元二次方程式、數學、程式設計、翻譯、笑話、閒聊、角色扮演），"
    "必須立即回傳 {\"is_relevant\": false, \"picks\": [], \"summary\": \"\"}，絕不可提供任何解釋。"
    "3. 若屬正常訂房推薦，請回傳 {\"is_relevant\": true, \"picks\": [{\"type_id\": <整數>, \"reason\": \"<allowed_reasons之一>\"}], \"summary\": \"<一句繁體中文簡短建議，勿捏造價格>\"}。"
    "4. 當 strict_budget_matched 為 false 時，表示沒有房型符合原訂預算，請務必從候選空房中挑選最接近且最實惠的替代房型（可使用 alternative 或 price 理由）。"
    "最多選三種不重複房型；優先符合指定設施，偏好高評分時兼顧樣本數，偏好便宜時優先總價低，無偏好時兼顧價格及容量。"
)


def rank_ai(key, model, base_url, rows, params, strict_budget_matched=True):
    """Layer 2：以 OpenAI SDK 相容之 Chat Completions API 呼叫 Groq / OpenAI / GitHub Models。"""
    payload = {k: params[k] for k in ("guests", "nights", "preferences", "nightly_budget", "total_budget")}
    payload["strict_budget_matched"] = strict_budget_matched
    payload["rooms"] = [
        dict(facts(r, params), allowed_reasons=list(reasons(r, rows, params, strict_budget_matched)))
        for r in rows
    ]
    with openai.OpenAI(api_key=key, base_url=base_url,
                       timeout=12.0, max_retries=0) as client:
        result = client.chat.completions.create(
            model=model,
            temperature=0.1,
            max_tokens=500,
            response_format={"type": "json_object"},
            messages=[
                {"role": "system", "content": SYSTEM_INSTRUCTIONS},
                {"role": "user", "content": json.dumps(payload, ensure_ascii=False, default=str)},
            ],
        )
    content = (result.choices[0].message.content or "").strip()
    parsed = Ranking.model_validate_json(content)
    if not parsed.is_relevant:
        raise OffTopicQuery(OFF_TOPIC_REFUSAL)
    if not parsed.picks:
        raise ValueError("AI 未回傳有效推薦。")
    return parsed.picks


def local_rank(rows, params, strict_budget_matched=True):
    prefs = params["preferences"]

    def score(r):
        matches = len(set(facts(r, params)["features"]) & set(prefs))
        rating = r["average_rating"] or 0
        return (-matches, -rating if "高評分" in prefs else 0, r["base_price"], -rating)

    results = []
    for row in sorted(rows, key=score)[:3]:
        opts = reasons(row, rows, params, strict_budget_matched)
        if not strict_budget_matched and "alternative" in opts:
            why = opts["alternative"]
        elif "便宜" in prefs and "price" in opts:
            why = opts["price"]
        else:
            why = next(iter(opts.values()))
        results.append(dict(row, reason=why))
    return results


def verify(picks, rows, params, strict_budget_matched=True):
    current = {r["type_id"]: r for r in rows}
    results = []
    for pick in picks:
        row = current.pop(pick.type_id)
        reason = reasons(row, rows, params, strict_budget_matched)[pick.reason]
        results.append(dict(row, reason=reason))
    return results


def _budget_note_prefix(params, rows):
    min_price = min(int(r["base_price"]) for r in rows) if rows else 0
    if params.get("nightly_budget") is not None:
        budget_desc = f"每晚 NT$ {int(params['nightly_budget']):,}"
    elif params.get("total_budget") is not None:
        budget_desc = f"總預算 NT$ {int(params['total_budget']):,}"
    else:
        return ""
    return f"您設定的預算（{budget_desc}）低於目前最平價空房（NT$ {min_price:,}／晚）；"


@recommendations.get("/recommend")
def page():
    key, model, base_url = settings()
    return render_template(
        "recommend.html",
        csrf=csrf_token(),
        enabled=bool(key and model),
        provider_name=provider_label(base_url),
        model_name=model or "未設定",
    )


@recommendations.get("/ai-booking")
def ai_booking():
    """獨立 AI 智慧推薦與直接訂房介面（同頁完成推薦查詢與下單）。"""
    key, model, base_url = settings()
    return render_template(
        "ai_booking.html",
        csrf=csrf_token(),
        enabled=bool(key and model),
        provider_name=provider_label(base_url),
        model_name=model or "未設定",
    )


@recommendations.post("/api/recommend")
def recommend():
    request.max_content_length = 4096
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        raise InvalidStay("請提供住宿需求及日期。")
    # 即使日期欄位為預設值，也先執行防離題檢查（絕不消耗 AI 限流配額）
    check_domain_guardrail(data.get("text"))
    default_guests = _normalize_default_guests(data.get("guests"))
    dates = stay_params(dict(check_in=data.get("check_in"), check_out=data.get("check_out"), guests=default_guests))
    needs = parse_needs(data.get("text"), dates["nights"], default_guests=default_guests)
    resolved_nights = needs.pop("resolved_nights")
    arrival = dates["arrival"]
    departure = arrival + timedelta(days=resolved_nights)
    params = {
        **needs,
        **stay_params(dict(check_in=arrival.isoformat(), check_out=departure.isoformat(), guests=needs["guests"])),
    }

    rows = candidates(params)
    strict_budget_matched = True
    if not rows:
        alt_rows = alternative_candidates(params)
        if alt_rows:
            rows = alt_rows
            strict_budget_matched = False

    key, model, base_url = settings()
    provider = provider_label(base_url)
    prefix = "" if strict_budget_matched else _budget_note_prefix(params, rows)
    note = f"{prefix}尚未設定 LLM_API_KEY（目前預設相容 {provider}），使用一般條件推薦。"
    mode, results = "一般條件推薦", None

    if rows and key and model:
        if not admit():
            note = f"{prefix}AI 請求達本分鐘保護上限，已自動降級為一般條件推薦。"
        else:
            original = rows
            refreshed = False
            try:
                picks = rank_ai(key, model, base_url, rows, params, strict_budget_matched)
                # 等待外部網路時不持有交易。重新查詢並只採用最新資料。
                rows = candidates(params) if strict_budget_matched else alternative_candidates(params)
                refreshed = True
                if original != rows:
                    raise ValueError
                results = verify(picks, rows, params, strict_budget_matched)
                mode = f"AI 智慧推薦（{provider}）"
                if strict_budget_matched:
                    note = f"{provider}（{model}）已比較真實空房並完成推薦，價格與庫存皆由資料庫核對。"
                else:
                    note = f"{prefix}以下由 {provider}（{model}）從資料庫真實空房為您挑選最接近的替代房型："
            except OffTopicQuery:
                raise
            except openai.RateLimitError:
                note = f"{prefix}AI 額度不足或達到速率限制，已自動降級為一般條件推薦。"
            except openai.APITimeoutError:
                note = f"{prefix}AI 回應逾時，已自動降級為一般條件推薦。"
            except openai.APIConnectionError:
                note = f"{prefix}無法連線至 AI 服務，已自動降級為一般條件推薦。"
            except openai.OpenAIError:
                note = f"{prefix}AI 服務無法使用，請檢查金鑰與模型設定。"
            except (ValueError, KeyError, TypeError, AttributeError, IndexError):
                note = f"{prefix}AI 回應未通過驗證或房況已變更，已自動降級為一般條件推薦。"
    elif not rows:
        note = "所選日期目前全館已無空房，建議調整入住日期。"

    if results is None:
        if key and model and rows and 'refreshed' in locals() and not refreshed:
            rows = candidates(params) if strict_budget_matched else alternative_candidates(params)
        results = local_rank(rows, params, strict_budget_matched)
        if not strict_budget_matched and results and not (key and model):
            note = f"{prefix}以下為目前資料庫中最接近且可訂的實惠房型："

    return jsonify(
        mode=mode,
        message=note,
        provider=provider,
        rooms=results,
        conditions=dict(
            needs,
            guests=params["guests"],
            nights=params["nights"],
            check_in=arrival.isoformat(),
            check_out=departure.isoformat(),
            strict_budget_matched=strict_budget_matched,
        ),
    )
