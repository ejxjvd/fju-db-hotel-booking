"""Review Use Cases（公開評價、多筆待評查詢、三策略身分驗證）。"""  # 模組說明：處理評價查詢與提交的應用層邏輯
import re  # 匯入正規表達式模組，用於檢查編號格式與防個資

from domain.policies import resolve_review_strategy  # 匯入策略解析函式，決定要用的評價驗證方式
from domain.value_objects import DomainError, EmailAddress, PhoneNumber  # 匯入錯誤例外與 Email／電話值物件


class ReviewService:  # 應用層服務：負責協調評價彙總、待評查詢與提交驗證
    def __init__(self, review_repo):  # 建構子：透過依賴注入接收評價 Repository
        self.reviews = review_repo  # 儲存評價資料存取物件

    def summary(self) -> dict:  # 取得全館與各房型的評分摘要統計
        return self.reviews.summary()  # 交由 Repository 計算各房型平均星等與評價數

    def list_public(self, type_id_raw: str | None = None) -> list[dict]:  # 取得公開匿名評論列表，可依房型篩選
        type_id = None  # 預設不篩選特定房型（查全部）
        if type_id_raw is not None and str(type_id_raw).strip() != "":  # 若前端有傳入非空白的房型編號
            raw = str(type_id_raw).strip()  # 轉為字串並去除前後空白
            if not re.fullmatch(r"[1-9][0-9]{0,9}", raw) or int(raw) > 2147483647:  # 檢查是否為合法正整數且不超出 INT4 上限
                raise DomainError("房型編號無效。")  # 格式錯誤時回傳 HTTP 400
            type_id = int(raw)  # 轉為整數供 SQL 參數化查詢使用
        return self.reviews.list_public(type_id)  # 呼叫 Repository 回傳公開評論清單

    def lookup_reviewable(self, payload: dict) -> list[dict]:  # 依手機與 Email 查詢房客名下已完成住宿（供多筆挑選）
        phone = PhoneNumber.parse(payload.get("phone", ""))  # 正規化並驗證完整手機號碼（禁只用末四碼防枚舉）
        email = EmailAddress.parse(payload.get("email", ""))  # 正規化並驗證電子郵件格式（統一轉小寫）
        return self.reviews.lookup_reviewable(phone, email)  # 交由 Repository 查詢該房客可評價或已評價之紀錄

    def submit_review(self, payload: dict) -> dict:  # 驗證並提交一筆住宿評價
        rid_raw = str(payload.get("reservation_id", "")).strip()  # 取得訂房編號並去除空白
        if not re.fullmatch(r"[1-9][0-9]{0,9}", rid_raw) or int(rid_raw) > 2147483647:  # 驗證訂房編號為有效正整數且未溢位
            raise DomainError("請先選擇要評價的訂房紀錄或輸入有效的訂房編號。")  # 無效編號時退回請求
        rid = int(rid_raw)  # 轉為整數型態

        rating = payload.get("rating")  # 取出星等評分欄位
        if type(rating) is not int or not 1 <= rating <= 5:  # 嚴格限制為整數型態且介於 1 至 5（排除布林值 True/False）
            raise DomainError("請選擇 1 至 5 顆星。")  # 星等不合法時回傳錯誤

        comment = payload.get("comment")  # 取出住宿評論文字
        if (  # 開始檢查評論內容的型態、長度與控制字元
            not isinstance(comment, str)  # 必須是字串型態
            or not comment.strip()  # 去除空白後不可為空內容
            or len(comment) > 500  # 限制最多 500 字避免過長或濫用
            or re.search(r"[\x00-\x08\x0b\x0c\x0e-\x1f\ud800-\udfff]", comment)  # 禁止夾帶不可見控制字元或非法代理字元
        ):  # 條件群組結束
            raise DomainError("請填寫 1 至 500 字的住宿評論。")  # 評論格式不符合時拒絕送出
        if re.search(r"@|(?:[0-9][ ().+-]*){8}|[A-Za-z][12][0-9]{8}", comment):  # 防護公開個資：阻擋 Email、8 碼以上電話或台灣身分證字號
            raise DomainError("請移除電子郵件、電話或證件號碼後再送出。")  # 偵測到疑似個資時退回請房客移除

        strategy = resolve_review_strategy(payload.get("auth_mode"), payload)  # 依驗證模式挑選 GoF 策略物件（手機+Email 或 訂房編號+手機）
        return self.reviews.submit_review(  # 呼叫 Repository 在寫入交易內鎖單、驗證並新增評價
            reservation_id=rid,  # 傳入已驗證的訂房編號
            rating=rating,  # 傳入 1–5 整數星等
            comment=comment.strip(),  # 傳入去首尾空白的評論內容
            strategy=strategy,  # 傳入選定的身分驗證策略
            credentials=payload,  # 傳入驗證所需的電話／Email 憑證資料
        )  # 結束 submit_review 呼叫
