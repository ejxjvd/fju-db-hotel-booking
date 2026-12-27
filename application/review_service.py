"""Review Use Cases（公開評價、多筆待評查詢、三策略身分驗證）。"""
# 載入 re 模組，供後面的程式使用。
import re

# 從 domain.policies 匯入這裡要使用的功能：resolve_review_strategy。
from domain.policies import resolve_review_strategy
# 從 domain.value_objects 匯入這裡要使用的功能：DomainError, EmailAddress, PhoneNumber。
from domain.value_objects import DomainError, EmailAddress, PhoneNumber


# 評價 Service 負責驗證資格及內容，SQL 交給 Repository。
class ReviewService:
    # 定義 __init__ 函式，供其他地方呼叫。
    def __init__(self, review_repo):
        # 設定 self.reviews：評價資料操作物件。
        self.reviews = review_repo

    # 定義 summary 函式，供其他地方呼叫。
    def summary(self) -> dict:
        # 將結果回傳給呼叫端：self.reviews.summary()。
        return self.reviews.summary()

    # 依規定篩選有資格留下評價的訂單。
    def list_public(self, type_id_raw: str | None = None) -> list[dict]:
        # 設定 房型 ID：None。
        type_id = None
        # 檢查條件是否成立：type_id_raw is not None and str(type_id_raw).strip() != ""。
        if type_id_raw is not None and str(type_id_raw).strip() != "":
            # 設定 raw：str(type_id_raw).strip()。
            raw = str(type_id_raw).strip()
            # 檢查條件是否成立：not re.fullmatch(r"[1-9][0-9]{0,9}", raw) or int(raw) > 2147483647。
            if not re.fullmatch(r"[1-9][0-9]{0,9}", raw) or int(raw) > 2147483647:
                # 拋出例外，中止目前流程：DomainError("房型編號無效。")。
                raise DomainError("房型編號無效。")
            # 設定 房型 ID：int(raw)。
            type_id = int(raw)
        # 將結果回傳給呼叫端：self.reviews.list_public(type_id)。
        return self.reviews.list_public(type_id)

    # 驗證客人身分，避免他人替訂單留下評價。
    def lookup_reviewable(self, payload: dict) -> list[dict]:
        # 設定 電話
        phone = PhoneNumber.parse(payload.get("phone", ""))
        # 設定 電子郵件
        email = EmailAddress.parse(payload.get("email", ""))
        return self.reviews.lookup_reviewable(phone, email)

    # 確認送入的訂單 ID 格式正確。
    def submit_review(self, payload: dict) -> dict:
        rid_raw = str(payload.get("reservation_id", "")).strip()
        # 檢查條件是否成立：not re.fullmatch(r"[1-9][0-9]{0,9}", rid_raw) or int(rid_raw) > 2147483647。
        if not re.fullmatch(r"[1-9][0-9]{0,9}", rid_raw) or int(rid_raw) > 2147483647:
            # 拋出例外，中止目前流程：DomainError("請先選擇要評價的訂房紀錄或輸入有效的訂房編號。")。
            raise DomainError("請先選擇要評價的訂房紀錄或輸入有效的訂房編號。")
        # 設定 訂單 ID：int(rid_raw)。
        rid = int(rid_raw)

        # 星數只能在允許的範圍內。
        rating = payload.get("rating")
        # 檢查條件是否成立：type(rating) is not int or not 1 <= rating <= 5。
        if type(rating) is not int or not 1 <= rating <= 5:
            # 拋出例外，中止目前流程：DomainError("請選擇 1 至 5 顆星。")。
            raise DomainError("請選擇 1 至 5 顆星。")

        # 檢查評價文字，不直接寫入任何使用者輸入。
        comment = payload.get("comment")
        # 檢查評論條件是否成立：
        if (
            not isinstance(comment, str)
            or not comment.strip()
            or len(comment) > 500
            or re.search(r"[\x00-\x08\x0b\x0c\x0e-\x1f\ud800-\udfff]", comment)
        ):
            # 拋出例外，中止目前流程：DomainError("請填寫 1 至 500 字的住宿評論。")。
            raise DomainError("請填寫 1 至 500 字的住宿評論。")
        # 檢查可能含有個人資料的留言。
        if re.search(r"@|(?:[0-9][ ().+-]*){8}|[A-Za-z][12][0-9]{8}", comment):
            # 拋出例外，中止目前流程：DomainError("請移除電子郵件、電話或證件號碼後再送出。")。
            raise DomainError("請移除電子郵件、電話或證件號碼後再送出。")

        # 完成檢查後，由資料庫層確認資格並儲存。
        strategy = resolve_review_strategy(payload.get("auth_mode"), payload)
        # 將結果回傳給呼叫端：self.reviews.submit_review(。
        return self.reviews.submit_review(
            # 設定訂單 ID。
            reservation_id=rid,
            # 設定星級評分。
            rating=rating,
            # 設定 comment.strip()。
            comment=comment.strip(),
            # 設定 strategy。
            strategy=strategy,
            # 設定送出資料。
            credentials=payload,
        )
