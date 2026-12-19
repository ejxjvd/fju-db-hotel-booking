"""Review Use Cases（公開評價、多筆待評查詢、三策略身分驗證）。"""
import re

from domain.policies import resolve_review_strategy
from domain.value_objects import DomainError, EmailAddress, PhoneNumber


class ReviewService:
    def __init__(self, review_repo):
        self.reviews = review_repo

    def summary(self) -> dict:
        return self.reviews.summary()

    def list_public(self, type_id_raw: str | None = None) -> list[dict]:
        type_id = None
        if type_id_raw is not None and str(type_id_raw).strip() != "":
            raw = str(type_id_raw).strip()
            if not re.fullmatch(r"[1-9][0-9]{0,9}", raw) or int(raw) > 2147483647:
                raise DomainError("房型編號無效。")
            type_id = int(raw)
        return self.reviews.list_public(type_id)

    def lookup_reviewable(self, payload: dict) -> list[dict]:
        phone = PhoneNumber.parse(payload.get("phone", ""))
        email = EmailAddress.parse(payload.get("email", ""))
        return self.reviews.lookup_reviewable(phone, email)

    def submit_review(self, payload: dict, legacy_code_fn) -> dict:
        rid_raw = str(payload.get("reservation_id", "")).strip()
        if not re.fullmatch(r"[1-9][0-9]{0,9}", rid_raw) or int(rid_raw) > 2147483647:
            raise DomainError("請先選擇要評價的訂房紀錄或輸入有效的訂房編號。")
        rid = int(rid_raw)

        rating = payload.get("rating")
        if type(rating) is not int or not 1 <= rating <= 5:
            raise DomainError("請選擇 1 至 5 顆星。")

        comment = payload.get("comment")
        if (
            not isinstance(comment, str)
            or not comment.strip()
            or len(comment) > 500
            or re.search(r"[\x00-\x08\x0b\x0c\x0e-\x1f\ud800-\udfff]", comment)
        ):
            raise DomainError("請填寫 1 至 500 字的住宿評論。")
        if re.search(r"@|(?:[0-9][ ().+-]*){8}|[A-Za-z][12][0-9]{8}", comment):
            raise DomainError("請移除電子郵件、電話或證件號碼後再送出。")

        strategy = resolve_review_strategy(payload.get("auth_mode"), payload)
        return self.reviews.submit_review(
            reservation_id=rid,
            rating=rating,
            comment=comment.strip(),
            strategy=strategy,
            credentials=payload,
            legacy_code_fn=legacy_code_fn,
        )
