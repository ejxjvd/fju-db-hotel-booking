"""向後相容模組：導向 Domain Value Objects（StayPeriod）。"""
from domain.value_objects import DomainError as InvalidStay, StayPeriod, TAIPEI


def stay_params(args):
    period = StayPeriod.parse(args.get("check_in", ""), args.get("check_out", ""))
    import re

    guests = str(args.get("guests", ""))
    if not re.fullmatch(r"[1-9][0-9]{0,8}", guests):
        raise InvalidStay("入住人數須為正整數，最多 9 位數。")
    return dict(
        arrival=period.check_in,
        departure=period.check_out,
        guests=int(guests),
        nights=period.nights,
    )
