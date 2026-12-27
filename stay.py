# 這段是多行字串（可能是文件說明、SQL 或提示詞），保留原字串以免改變程式行為。
"""向後相容模組：導向 Domain Value Objects（StayPeriod）。"""
# 從 domain.value_objects 匯入這裡要使用的功能：DomainError as InvalidStay, StayPeriod, TAIPEI。
from domain.value_objects import DomainError as InvalidStay, StayPeriod, TAIPEI


# 統一解析查房與訂房所需的住宿日期參數。
def stay_params(args):
    # 設定 period：StayPeriod.parse(args.get("check_in", ""), args.get("check_out", ""))。
    period = StayPeriod.parse(args.get("check_in", ""), args.get("check_out", ""))
    # 載入 re 模組，供後面的程式使用。
    import re

    # 設定 入住人數：str(args.get("guests", ""))。
    guests = str(args.get("guests", ""))
    # 檢查條件是否成立：not re.fullmatch(r"[1-9][0-9]{0,8}", guests)。
    if not re.fullmatch(r"[1-9][0-9]{0,8}", guests):
        # 拋出例外，中止目前流程：InvalidStay("入住人數須為正整數，最多 9 位數。")。
        raise InvalidStay("入住人數須為正整數，最多 9 位數。")
    # 將結果回傳給呼叫端：dict(。
    return dict(
        # 設定 入住日：period.check_in。
        arrival=period.check_in,
        # 設定 退房日：period.check_out。
        departure=period.check_out,
        # 設定 入住人數：int(guests)。
        guests=int(guests),
        # 設定 住宿晚數：period.nights。
        nights=period.nights,
    )
