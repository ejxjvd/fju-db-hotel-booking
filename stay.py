"""空房搜尋、推薦及訂房共用的驗證與日期重疊規則。"""
from datetime import date, datetime
import re
from zoneinfo import ZoneInfo

TAIPEI = ZoneInfo("Asia/Taipei")


class InvalidStay(ValueError):
    """住宿或房客欄位驗證失敗。"""


def stay_params(args):
    # 日期以飯店所在地的日曆日為準，避免用戶端時區影響判斷。
    start, end = args.get("check_in", ""), args.get("check_out", "")
    try:
        if not all(isinstance(d, str) and re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}", d) for d in (start, end)):
            raise ValueError
        arrival, departure = date.fromisoformat(start), date.fromisoformat(end)
    except ValueError:
        raise InvalidStay("請提供有效的入住及退房日期。")
    if arrival < datetime.now(TAIPEI).date():
        raise InvalidStay("入住日期不可早於今天。")
    if departure <= arrival:
        raise InvalidStay("退房日期必須晚於入住日期。")

    guests = str(args.get("guests", ""))
    if not re.fullmatch(r"[1-9][0-9]{0,8}", guests):
        raise InvalidStay("入住人數須為正整數，最多 9 位數。")
    return dict(arrival=arrival, departure=departure, guests=int(guests),
                nights=(departure - arrival).days)


NO_OVERLAP = """
    NOT EXISTS (
        SELECT 1 FROM public.reservations b
        WHERE b.room_id = r.room_id AND b.status <> 'Cancelled'
          AND b.check_in_date < %(departure)s AND b.check_out_date > %(arrival)s
    )
"""


