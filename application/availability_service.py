"""Availability & Room Catalog Query Service（CQRS 唯讀端，零商業營收）。"""  # 模組說明：專門處理房型介紹與即時房態的唯讀查詢
from datetime import timedelta  # 匯入時間差類別，用來計算「今天 + 1 天」

from domain.value_objects import DomainError, StayPeriod, taipei_today  # 匯入領域錯誤、住宿區間值物件與台北今天日期函式


class AvailabilityService:  # 應用層服務：負責協調房型目錄與即時房態查詢流程
    def __init__(self, catalog_repo):  # 建構子：透過依賴注入接收房型查詢 Repository
        self.catalog = catalog_repo  # 儲存 Repository 實例，讓此層不直接寫死 SQL

    def list_room_types(self) -> list[dict]:  # 取得全部房型的公開詳細清單
        return self.catalog.list_room_types_detail()  # 交由 Repository 查詢房型檢視表並回傳

    def get_room_detail(self, type_id: int) -> dict | None:  # 依房型編號取得單一房型完整介紹
        return self.catalog.get_room_type_detail(type_id)  # 回傳該房型規格、設施與評價，查無則為 None

    def get_rack_for_dates(self, check_in_raw: str | None, check_out_raw: str | None) -> dict:  # 取得指定日期區間的即時房態儀表板資料
        today = taipei_today()  # 取得台北時區的今天日期，避免雲端 UTC 時區偏移
        ci = (check_in_raw or "").strip()  # 將入住日字串轉為去空白文字（None 視同空字串）
        co = (check_out_raw or "").strip()  # 將退房日字串轉為去空白文字（None 視同空字串）
        if not ci and not co:  # 若使用者沒填任何日期，採用預設區間
            period = StayPeriod(check_in=today, check_out=today + timedelta(days=1))  # 預設查詢「今天入住、明天退房」共 1 晚
        elif bool(ci) != bool(co):  # 若只填了入住日或退房日其中一個
            raise DomainError("請同時提供入住日期與退房日期。")  # 拋出領域錯誤（HTTP 400）要求補齊日期
        else:  # 兩個日期都有填寫時進行格式與範圍驗證
            period = StayPeriod.parse(ci, co, allow_past=True)  # 解析日期並確保退房晚於入住（房態檢視允許看過去日期）
            if period.nights > 31:  # 限制單次查詢上限，避免過長區間造成資料庫負擔
                raise DomainError("房態檢視區間最多 31 晚。")  # 超過 31 晚時回傳錯誤提示
        return self.catalog.get_room_rack(period)  # 呼叫 Repository 查詢該區間 2F–6F 實體房態與統計指標
