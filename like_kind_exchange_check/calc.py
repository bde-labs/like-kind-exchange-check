import calendar
from datetime import date, timedelta
from decimal import Decimal
from typing import List, NamedTuple, Optional, Set, Tuple

from .model import Disaster, Exchange

NO_ROLLOVER = ("no weekend rollover applied; FS-2008-18 says the limits cannot be extended except for presidentially declared disasters "
               "and does not mention weekends; section 7503 application disputed")


class Deadlines(NamedTuple):
    start: date
    ident_end: date
    exchange_end: date
    notes: List[Tuple[str, str]]


def money(value: Decimal) -> str:
    if value == value.to_integral_value():
        return format(int(value), ",d")
    return format(value.quantize(Decimal("0.01")), ",f")


def plus_year(day: date) -> date:
    return date(day.year + 1, day.month, min(day.day, calendar.monthrange(day.year + 1, day.month)[1]))


def postpone(deadline: date, disaster: Disaster, due: date) -> date:
    return min(max(deadline + timedelta(days=120), disaster.general_end), due, plus_year(deadline))


def deadlines(exchange: Exchange, holidays: Set[date]) -> Deadlines:
    notes: List[Tuple[str, str]] = []
    start = min(r.day for r in exchange.relinquished)
    ident_end = start + timedelta(days=45)
    limit = start + timedelta(days=180)
    exchange_end = min(limit, exchange.due)
    if exchange.due < limit:
        notes.append(("info", "the return due date %s is the binding limit (180th day is %s)" % (exchange.due.isoformat(), limit.isoformat())))
    disaster = exchange.disaster
    if disaster is not None:
        covered = disaster.affected and max(r.day for r in exchange.relinquished) <= disaster.day
        moved_any = False
        if covered and ident_end >= disaster.day:
            moved = postpone(ident_end, disaster, exchange.due)
            notes.append(("info", "disaster postponement: identification end %s moves to %s" % (ident_end.isoformat(), moved.isoformat())))
            ident_end, moved_any = moved, True
        if covered and exchange_end >= disaster.day:
            moved = postpone(exchange_end, disaster, exchange.due)
            notes.append(("info", "disaster postponement: exchange end %s moves to %s" % (exchange_end.isoformat(), moved.isoformat())))
            exchange_end, moved_any = moved, True
        if not moved_any:
            notes.append(("info", "disaster postponement: no change to the deadlines"))
    for name, end in (("identification end", ident_end), ("exchange end", exchange_end)):
        if end.weekday() >= 5 or end in holidays:
            notes.append(("info", "%s %s is a %s: %s" % (name, end.isoformat(), "holiday" if end in holidays else end.strftime("%A"), NO_ROLLOVER)))
    return Deadlines(start, ident_end, exchange_end, notes)
