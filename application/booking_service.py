"""Booking Use Cases（下單預覽房號／樓層、確認訂房、自助查單、入住前取消、刪除已取消紀錄）。"""  # 模組說明：涵蓋訂房生命週期的所有應用層使用案例
from decimal import Decimal  # 匯入高精度十進位數值，避免金額計算產生浮點誤差
import re  # 匯入正規表達式模組，用於嚴格檢查正整數輸入

from domain.value_objects import (  # 匯入領域層的錯誤類別與各種自我驗證值物件
    ConflictError,  # 狀態衝突或併發搶房錯誤（HTTP 409）
    DomainError,  # 一般業務規則違反錯誤（HTTP 400）
    EmailAddress,  # 正規化電子郵件值物件（統一轉小寫）
    GuestName,  # 房客姓名值物件（僅限中英文，禁數字與符號）
    PhoneNumber,  # 正規化電話值物件（去分隔符、+8869 轉 09）
    RoomFloor,  # 樓層值物件（由房號推導，如 401 -> 4F）
    StayPeriod,  # 半開區間 [入住日, 退房日) 住宿期間值物件
)  # 結束 domain.value_objects 匯入


def parse_positive_int(raw, label: str) -> int:  # 共用驗證工具：將輸入安全轉為正整數
    text = str(raw if raw is not None else "").strip()  # 轉成字串並去除空白，None 先轉空字串避免變 "None"
    if not re.fullmatch(r"[1-9][0-9]{0,8}", text):  # 限制開頭為 1–9 且最多 9 位數的正整數（拒 0、負數、小數與溢位）
        raise DomainError(f"{label}須為正整數。")  # 格式不符時拋出清楚的錯誤訊息（HTTP 400）
    return int(text)  # 驗證通過後轉成 Python 整數回傳


class BookingService:  # 應用層服務：負責協調訂房、查單、取消與刪除流程
    def __init__(self, catalog_repo, reservation_repo):  # 建構子：注入房型查詢與訂單交易兩個 Repository
        self.catalog = catalog_repo  # 負責讀取房型資訊與該房型可用房號清單
        self.reservations = reservation_repo  # 負責寫入訂單、鎖房防改價與查詢取消

    def prepare_booking_page(self, type_id_raw, check_in_raw, check_out_raw, guests_raw, room_id_raw=None) -> dict:  # 準備 /booking 確認頁所需的房況、樓層房號與試算金額
        type_id = parse_positive_int(type_id_raw, "房型編號")  # 驗證房型編號為合法正整數
        guests = parse_positive_int(guests_raw, "入住人數")  # 驗證入住人數為合法正整數
        period = StayPeriod.parse(check_in_raw or "", check_out_raw or "")  # 驗證日期格式、不可早於台北今日且退房晚於入住

        room_type = self.catalog.get_room_type_detail(type_id)  # 從資料庫讀取該房型的牌價、容量與詳細規格
        if not room_type or guests > room_type["capacity"]:  # 檢查房型是否存在，以及人數是否超過房型上限
            raise DomainError("房型不存在或入住人數超過房型容量。")  # 不合法時阻止進入訂房頁

        available_rooms = self.catalog.list_available_rooms_for_type(type_id, period)  # 查詢該房型在此日期區間內真正沒有訂單與維修衝突的實體客房
        if not available_rooms:  # 若此房型在所選日期已經全部客滿或維修中
            raise ConflictError("此房型在所選日期已無空房，請重新查詢其他日期或房型。")  # 回傳 HTTP 409 請旅客另選

        selected = available_rooms[0]  # 預設先挑選房號排序第一間的可用客房
        if room_id_raw not in (None, ""):  # 若旅客從即時房態頁有指定特定房號（room_id）
            pref_id = parse_positive_int(room_id_raw, "房號編號")  # 驗證指定房號編號為正整數
            matched = next((r for r in available_rooms if r["room_id"] == pref_id), None)  # 在該房型的可用清單中尋找指定房號（同時驗證該房號屬於此房型）
            if not matched:  # 若該房號剛被訂走、排維修或不屬於此房型
                raise ConflictError(  # 回傳 HTTP 409 並附上同房型其他空房讓前端切換
                    "您點選的房間目前已非空房或不屬於此房型，請改選下列其他同房型空房。",  # 錯誤提示訊息
                    payload={"available_alternatives": available_rooms},  # 夾帶可改選的同房型替代空房清單
                )  # 結束 ConflictError 拋出
            selected = matched  # 核對成功，使用旅客指定的那一間房

        total_price = Decimal(room_type["base_price"]) * period.nights  # 由伺服器端依資料庫牌價乘以住宿晚數試算總額（絕不採信前端價格）
        return {  # 組合傳給 booking.html 模板渲染的完整資料字典
            "stay": {  # 住宿條件與預選實體客房資訊
                "type_id": type_id,  # 房型編號
                "arrival": period.check_in.isoformat(),  # 入住日期（YYYY-MM-DD）
                "departure": period.check_out.isoformat(),  # 退房日期（YYYY-MM-DD）
                "guests": guests,  # 入住人數
                "nights": period.nights,  # 住宿晚數
                "room_id": selected["room_id"],  # 預選客房編號
                "room_number": selected["room_number"],  # 預選房號（如 401）
                "floor": selected["floor"],  # 預選樓層（如 4F）
            },  # 結束 stay 字典
            "room": {  # 房型規格與金額摘要
                "type_name": room_type["type_name"],  # 房型名稱
                "base_price": room_type["base_price"],  # 每晚牌價
                "capacity": room_type["capacity"],  # 最多可住人數
                "area_sqm": room_type["area_sqm"],  # 坪數／平方公尺
                "bed_config": room_type["bed_config"],  # 床型配置
                "window_view": room_type["window_view"],  # 窗景說明
                "lighting_note": room_type["lighting_note"],  # 採光說明
                "total_price": total_price,  # 後端重算的住宿總價
            },  # 結束 room 字典
            "available_rooms": available_rooms,  # 同房型所有可切換的空房列表
        }  # 結束回傳字典

    def create_booking(self, payload: dict) -> dict:  # 驗證訂房表單並委派 Repository 建立正式訂單
        type_id = parse_positive_int(payload.get("type_id"), "房型編號")  # 驗證房型編號為正整數
        guests = parse_positive_int(payload.get("guests"), "入住人數")  # 驗證入住人數為正整數
        period = StayPeriod.parse(payload.get("check_in", ""), payload.get("check_out", ""))  # 驗證入住與退房日期合法且未過期

        pref_raw = payload.get("room_id")  # 取得選填的指定房號編號（AI 同頁下訂可能不指定）
        preferred_room_id = parse_positive_int(pref_raw, "房號編號") if pref_raw not in (None, "") else None  # 有填就驗證正整數，未填交由後端自動配房

        last_name = GuestName.parse(payload.get("last_name", ""), "姓氏").value  # 驗證姓氏僅含合法中英文文字並去除多餘空白
        first_name = GuestName.parse(payload.get("first_name", ""), "名字").value  # 驗證名字僅含合法中英文文字並去除多餘空白

        guest_info = {  # 打包通過驗證的房客聯絡資料
            "last_name": last_name,  # 已驗證的姓氏
            "first_name": first_name,  # 已驗證的名字
            "email": EmailAddress.parse(payload.get("email", "")),  # 正規化電子郵件（統一小寫防重複帳號）
            "phone": PhoneNumber.parse(payload.get("phone", "")),  # 正規化完整電話號碼（防不同格式比對失敗）
        }  # 結束 guest_info 字典
        return self.reservations.create_reservation(  # 進入寫入交易：鎖房防改價、防帳號接管並寫入 Confirmed 訂單
            type_id=type_id,  # 房型編號（後端會驗證 room_id 確實屬於此 type_id）
            period=period,  # 已驗證的住宿半開區間
            guests=guests,  # 入住人數
            guest_info=guest_info,  # 房客資訊
            preferred_room_id=preferred_room_id,  # 指定房號（或 None 自動配房）
        )  # 結束 create_reservation 呼叫

    def lookup_bookings(self, payload: dict) -> list[dict]:  # 自助查單：支援「訂房編號＋手機」或「Email＋手機」
        phone = PhoneNumber.parse(payload.get("phone", ""))  # 強制驗證完整手機號碼（禁用末四碼防窮舉個資）
        resv_raw = str(payload.get("reservation_id") or "").strip()  # 取得選填的訂房編號並去空白
        email_raw = str(payload.get("email") or "").strip()  # 取得選填的電子郵件並去空白
        if resv_raw:  # 若使用者填了訂房編號，走「單號＋完整手機」模式
            rid = parse_positive_int(resv_raw, "訂房編號")  # 驗證訂房編號為正整數
            return self.reservations.lookup_guest_bookings(phone=phone, email=None, reservation_id=rid)  # 以單號與正規化手機查詢訂單
        if not email_raw:  # 若沒填單號也沒填 Email，憑證不足
            raise DomainError("請提供電子郵件或訂房編號，搭配完整聯絡電話查詢。")  # 拋出錯誤要求補齊第二項驗證資料
        email = EmailAddress.parse(email_raw)  # 驗證並正規化電子郵件
        return self.reservations.lookup_guest_bookings(phone=phone, email=email, reservation_id=None)  # 查出該房客名下全部歷史與未來訂單

    def cancel_booking(self, reservation_id: int, payload: dict, *, session_authorized: bool = False) -> dict:  # 取消指定訂單（軟狀態改 Cancelled 保留稽核紀錄）
        if session_authorized:  # 若是剛訂完房 30 分鐘內的同一瀏覽器 Session 快速取消
            return self.reservations.cancel_reservation(reservation_id, session_authorized=True)  # 憑伺服器簽發之 Session 授權直接執行取消
        phone = PhoneNumber.parse(payload.get("phone", ""))  # 否則必須提供並驗證完整手機號碼
        email_raw = str(payload.get("email") or "").strip()  # 取出選填的 Email 做雙重核對
        email = EmailAddress.parse(email_raw) if email_raw else None  # 有填 Email 就正規化，未填則傳 None
        return self.reservations.cancel_reservation(reservation_id, phone=phone, email=email, session_authorized=False)  # 交由 Repository 鎖單驗證身分與入住日限制後執行取消

    def delete_booking(self, reservation_id: int, payload: dict, *, session_authorized: bool = False) -> dict:  # 永久刪除指定訂單（Repository 會限制僅 Pending/Cancelled 可刪）
        if session_authorized:  # 若為同 Session 30 分鐘內授權操作
            return self.reservations.delete_reservation(reservation_id, session_authorized=True)  # 直接委派 Repository 鎖單檢查狀態並刪除
        phone = PhoneNumber.parse(payload.get("phone", ""))  # 非同 Session 操作須重新驗證完整手機號碼
        email_raw = str(payload.get("email") or "").strip()  # 取出選填的 Email
        email = EmailAddress.parse(email_raw) if email_raw else None  # 有填就驗證並正規化 Email
        return self.reservations.delete_reservation(reservation_id, phone=phone, email=email, session_authorized=False)  # 交由 Repository 執行權限與狀態檢查後刪除
