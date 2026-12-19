"""AI Concierge Use Case：整合雙層護欄、彈性解析、房型知識注入與 Layer 3 驗證。"""
from datetime import timedelta
from decimal import Decimal
import re
import unicodedata

import openai

from domain.policies import HotelDomainGuardrailSpec
from domain.value_objects import DomainError, OffTopicQueryError, StayPeriod
from infrastructure.llm_concierge_acl import provider_label

DIGITS = "零一二三四五六七八九"
UNITS = {"十": 10, "百": 100, "千": 1000, "萬": 10000}

# 語意同義詞表（供無 LLM 時之本機備援排序，強化「高透光」「窗戶」「安靜」等口語匹配）
SEMANTIC_GROUPS = {
    "採光": ("採光", "透光", "高透光", "陽光", "明亮", "通透", "日照", "自然光", "窗"),
    "窗戶": ("窗戶", "窗邊", "落地窗", "對外窗", "大窗", "景觀窗", "透光"),
    "安靜": ("安靜", "靜巷", "隔音", "氣密", "安穩", "不吵"),
    "工作": ("工作", "辦公", "遠端", "書桌", "開會", "wifi", "wi-fi", "網路", "插座", "出差"),
    "景觀": ("景觀", "夜景", "視野", "露台", "陽台", "高樓", "城市"),
    "浴缸": ("浴缸", "泡澡"),
    "家庭": ("家庭", "親子", "小孩", "餐桌", "寬敞", "客廳", "四人"),
}


def _chinese_number(match):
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


def _normalize_default_guests(raw_value) -> int:
    if raw_value is None or str(raw_value).strip() == "":
        return 2
    val = str(raw_value).strip()
    if not re.fullmatch(r"[1-9][0-9]?", val) or int(val) > 20:
        raise DomainError("入住人數須為 1 至 20 之正整數。")
    return int(val)


def parse_concierge_needs(text: str, default_nights: int, default_guests: int = 2) -> dict:
    sanitized = HotelDomainGuardrailSpec.validate_and_sanitize(text)
    s = unicodedata.normalize("NFKC", sanitized).lower()
    s = re.sub(r"(?<=\d),(?=\d{3}(?!\d))", "", re.sub(r"\s+", "", s))

    def scaled(match):
        raw = match[0]
        if "." in raw:
            if not re.fullmatch(r"[0-9]+\.[0-9]+[千萬]", raw):
                raise DomainError("請使用明確的預算金額，例如 3500 元。")
            return format((Decimal(raw[:-1]) * UNITS[raw[-1]]).normalize(), "f")
        if re.search(r"[百千萬][1-9]$", raw):
            raise DomainError("請使用完整金額，例如 15000 元或 1萬5千元。")
        return _chinese_number(match)

    if re.search(r"每人|每位|人均|每晚每人", s):
        raise DomainError("請改填整間房的每晚預算或整段住宿的總預算。")
    s = re.sub(r"[0-9]+(?:\.[0-9]+)?[千萬](?:[0-9]+[千百十]?)*", scaled, s)
    s = re.sub(r"[零一二兩三四五六七八九十百千萬]+(?=個?[人位晚夜名天大小]|元|塊|以下|以內|內|[,。！!、]|$)", _chinese_number, s)

    def family(match):
        adults, children = map(int, match.groups())
        if not adults:
            raise DomainError("請填寫入住總人數。")
        return f"{adults + children}人"

    s = re.sub(r"(\d+)個?大(?:人)?(?:加|和|與|、|,|\+)?(\d+)個?小(?:孩|朋友|童)?", family, s)
    s = re.sub(r"(\d+)個?大人", r"\1人", s)
    s = re.sub(r"(\d+)個?夜", r"\1晚", s)
    trip = re.search(r"(\d+)天(\d+)晚", s)
    if trip:
        if int(trip[1]) != int(trip[2]) + 1:
            raise DomainError("請確認住宿天數和晚數是否一致。")
        s = s.replace(trip[0], trip[2] + "晚")
    s = re.sub(r"(?<![住\d])1晚(?=預算|房價|\d)", "每晚", s)

    people = re.findall(r"(\d+)個?(?:人|位|名)", s)
    if re.search(r"[-.]\d+個?(?:人|位|名)", s) or len(people) > 1:
        raise DomainError("入住人數格式不明，請確認只有一個正整數人數。")
    if people:
        guests = int(people[0])
    elif re.search("獨旅|獨自|單人", s):
        guests = 1
    elif re.search("雙人|情侶", s):
        guests = 2
    elif re.search("三人", s):
        guests = 3
    elif re.search("四人|家庭|親子", s):
        guests = 4
    else:
        guests = _normalize_default_guests(default_guests)

    nights_mentioned = [int(n) for n in re.findall(r"(\d+)個?晚", s)]
    if len(set(nights_mentioned)) > 1:
        raise DomainError("需求中的住宿晚數不一致，請確認晚數。")
    resolved_nights = nights_mentioned[0] if nights_mentioned else default_nights
    if not 1 <= resolved_nights <= 30:
        raise DomainError("住宿晚數須為 1 至 30 晚。")

    budgets: dict[str, Decimal | None] = {"nightly_budget": None, "total_budget": None}
    labels = r"每晚|一晚|1晚|每夜|每房每晚|每日|每晚房價|總預算|總共|合計|總價|總額|整趟|全部|共計|共"
    work = re.sub(r"\d+個?(?:人|位|名)", "", s)
    work = re.sub(r"\d+個?晚", "", work)
    work = work.replace("nt$", "").replace("台幣", "").replace("新臺幣", "")
    prev = 0
    for match in re.finditer(r"[0-9]+(?:\.[0-9]+)?", work):
        if work[match.end():].startswith(("星", "顆星", "分")):
            raise DomainError("目前可用「評價好」排序，尚不支援指定最低星等。")
        prefix = work[prev:match.start()]
        if re.search(r"[-.十百千萬]$", prefix) or not re.fullmatch(r"[0-9]{1,10}(?:\.[0-9]{1,2})?", match[0]):
            raise DomainError("請使用完整金額，例如「每晚 3000 元」或「總預算 6000 元」。")
        kinds = re.findall(labels, prefix)
        if kinds:
            k = "nightly_budget" if kinds[-1].startswith(("每", "一", "1")) else "total_budget"
        elif re.search(r"總|共|整趟|全部|合計", prefix):
            k = "total_budget"
        else:
            k = "nightly_budget"
        if budgets[k] is not None:
            raise DomainError("每晚預算和總預算各限一個金額。")
        budgets[k] = Decimal(match[0])
        prev = match.end()

    matched_topics = [
        topic for topic, words in SEMANTIC_GROUPS.items()
        if any(w in s for w in words)
    ]
    prefs = list(matched_topics)
    if re.search("便宜|省錢|低價|平價|划算|經濟", s):
        prefs.append("便宜")
    if re.search("好評|評價|評分|高分|口碑", s):
        prefs.append("高評分")

    return {
        "sanitized_query": sanitized,
        "guests": guests,
        "resolved_nights": resolved_nights,
        "preferences": prefs,
        "matched_topics": matched_topics,
        **budgets,
    }


def local_semantic_rank(rows: list[dict], params: dict, strict_budget_matched: bool) -> list[dict]:
    topics = params.get("matched_topics") or []
    prefs = params.get("preferences") or []

    def haystack(row: dict) -> str:
        return " ".join(
            str(row.get(k) or "")
            for k in ("type_name", "description", "window_view", "lighting_note", "detailed_intro", "amenity_names")
        ).lower()

    def score(row: dict):
        text = haystack(row)
        raw_q = (params.get("sanitized_query") or "").lower()
        exact_boost = 0
        for kw in ("高透光", "落地窗", "270", "露台", "景觀浴缸", "雙層氣密", "隔音", "書桌", "餐桌", "客廳"):
            if kw in raw_q and kw in text:
                exact_boost += 4
        topic_hits = 0
        for topic in topics:
            words = SEMANTIC_GROUPS.get(topic, ())
            topic_hits += sum(1 for w in words if w in text)
        rating = float(row.get("average_rating") or 0)
        return (-(exact_boost + topic_hits), -rating if "高評分" in prefs else 0, float(row["base_price"]), -rating)

    results = []
    for row in sorted(rows, key=score)[:3]:
        text = haystack(row)
        hit_labels = [t for t in topics if any(w in text for w in SEMANTIC_GROUPS.get(t, ()))]
        if hit_labels:
            why = f"此房型在「{'、'.join(hit_labels)}」表現突出：{row.get('lighting_note') or row.get('window_view') or row.get('description')}"
        elif not strict_budget_matched:
            why = "雖高於原訂預算，但為所選日期目前有空房且最接近預算的實惠選擇。"
        elif "便宜" in prefs:
            why = "符合入住條件，且每晚房價在可選房型中相當實惠。"
        else:
            why = f"符合入住人數與日期，{row.get('window_view') or row.get('description') or ''}"
        results.append(dict(row, reason=why[:120]))
    return results


def _budget_prefix(params: dict, rows: list[dict]) -> str:
    min_price = min(int(r["base_price"]) for r in rows) if rows else 0
    if params.get("nightly_budget") is not None:
        return f"您設定的預算（每晚 NT$ {int(params['nightly_budget']):,}）低於目前最平價空房（NT$ {min_price:,}／晚）；"
    if params.get("total_budget") is not None:
        return f"您設定的預算（總預算 NT$ {int(params['total_budget']):,}）低於目前最平價空房（NT$ {min_price:,}／晚）；"
    return ""


class ConciergeService:
    def __init__(self, catalog_repo, rate_limiter, llm_adapter=None, *, llm_mode: str = "semantic"):
        self.catalog = catalog_repo
        self.rate_limiter = rate_limiter
        self.llm = llm_adapter
        self.llm_mode = llm_mode

    def recommend(self, payload: dict) -> dict:
        if not isinstance(payload, dict):
            raise DomainError("請提供住宿需求及日期。")
        text = payload.get("text", "")
        # 先跑 Layer 1（不耗限流配額、0 LLM Token）
        HotelDomainGuardrailSpec.validate_and_sanitize(text)

        default_guests = _normalize_default_guests(payload.get("guests"))
        base_period = StayPeriod.parse(payload.get("check_in", ""), payload.get("check_out", ""))
        needs = parse_concierge_needs(text, base_period.nights, default_guests=default_guests)

        resolved_period = StayPeriod(
            check_in=base_period.check_in,
            check_out=base_period.check_in + timedelta(days=needs["resolved_nights"]),
        )
        params = {
            **needs,
            "nights": resolved_period.nights,
            "check_in": resolved_period.check_in.isoformat(),
            "check_out": resolved_period.check_out.isoformat(),
        }

        strict_rows = self.catalog.search_available_room_types(
            resolved_period,
            params["guests"],
            params["nightly_budget"],
            params["total_budget"],
        )
        strict_budget_matched = True
        rows = strict_rows
        if not rows:
            alt_rows = self.catalog.search_available_alternatives(resolved_period, params["guests"])
            if alt_rows:
                rows = alt_rows
                strict_budget_matched = False

        base_url = getattr(self.llm, "base_url", "https://api.groq.com/openai/v1") if self.llm else "https://api.groq.com/openai/v1"
        provider = provider_label(base_url)
        prefix = "" if strict_budget_matched else _budget_prefix(params, rows)
        mode = "語意規則推薦"
        note = f"{prefix}目前使用語意規則推薦（已整合房型採光、窗戶與設施資料）。"
        results = None

        if rows and self.llm is not None and self.llm_mode == "semantic":
            if not self.rate_limiter.allow("global_llm"):
                note = f"{prefix}AI 請求達本分鐘保護上限，已自動降級為語意規則推薦。"
            else:
                original_snapshot = [(r["type_id"], int(r["base_price"]), int(r["available_count"])) for r in rows]
                try:
                    picks, summary, used_model = self.llm.rank_and_explain(
                        sanitized_query=needs["sanitized_query"],
                        rooms=rows,
                        params=params,
                        strict_budget_matched=strict_budget_matched,
                    )
                    # Layer 3：回應後二次查詢 DB 核對價格與房況是否異動
                    refreshed = (
                        self.catalog.search_available_room_types(
                            resolved_period, params["guests"], params["nightly_budget"], params["total_budget"]
                        )
                        if strict_budget_matched
                        else self.catalog.search_available_alternatives(resolved_period, params["guests"])
                    )
                    refreshed_snapshot = [(r["type_id"], int(r["base_price"]), int(r["available_count"])) for r in refreshed]
                    if refreshed_snapshot != original_snapshot:
                        rows = refreshed
                        raise ValueError("房況已變更")

                    row_map = {r["type_id"]: r for r in refreshed}
                    fallback_map = {
                        r["type_id"]: r["reason"]
                        for r in local_semantic_rank(refreshed, params, strict_budget_matched)
                    }
                    results = []
                    for p in picks:
                        item = dict(row_map[p["type_id"]])
                        item["reason"] = p["reason"] or fallback_map.get(p["type_id"]) or (item.get("lighting_note") or item.get("description") or "")
                        results.append(item)
                    mode = f"AI 智慧推薦（{provider}）"
                    if strict_budget_matched:
                        note = summary or f"{provider}（{used_model}）已結合房型內頁、採光與設施資料完成推薦，價格與空房均由資料庫核對。"
                    else:
                        note = f"{prefix}{summary or f'以下由 {provider}（{used_model}）為您挑選最接近的真實空房：'}"
                except OffTopicQueryError:
                    raise
                except openai.RateLimitError:
                    note = f"{prefix}AI 額度暫時達上限，已自動降級為語意規則推薦。"
                except (openai.APITimeoutError, openai.APIConnectionError):
                    note = f"{prefix}AI 服務連線逾時，已自動降級為語意規則推薦。"
                except openai.OpenAIError:
                    note = f"{prefix}AI 服務暫時無法使用，已自動降級為語意規則推薦。"
                except (ValueError, KeyError, TypeError, AttributeError):
                    note = f"{prefix}AI 回應未通過 Layer 3 驗證或房況剛變更，已自動降級為語意規則推薦。"
        elif not rows:
            note = "所選日期目前全館已無空房，建議調整入住日期。"

        if results is None:
            results = local_semantic_rank(rows, params, strict_budget_matched)

        return {
            "mode": mode,
            "message": note,
            "provider": provider,
            "rooms": results,
            "conditions": {
                "guests": params["guests"],
                "nights": params["nights"],
                "check_in": params["check_in"],
                "check_out": params["check_out"],
                "nightly_budget": float(params["nightly_budget"]) if params["nightly_budget"] is not None else None,
                "total_budget": float(params["total_budget"]) if params["total_budget"] is not None else None,
                "preferences": params["preferences"],
                "strict_budget_matched": strict_budget_matched,
            },
        }
