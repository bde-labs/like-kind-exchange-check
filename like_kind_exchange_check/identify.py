from datetime import date
from decimal import Decimal
from typing import List, NamedTuple, Tuple

from .calc import money
from .model import ZERO, Exchange, Ident


class Identified(NamedTuple):
    valid: List[Ident]
    rules: List[str]
    standing: List[Ident]
    notes: List[Tuple[str, str]]


def evaluate(exchange: Exchange, ident_end: date, exchange_end: date) -> Identified:
    notes: List[Tuple[str, str]] = []
    counted: List[Ident] = []
    for ident in exchange.idents:
        early = ident.received is not None and ident.received <= ident_end
        timely = ident.written and ident.sent is not None and ident.sent <= ident_end
        if not (early or timely):
            if ident.sent is not None and ident.sent > ident_end:
                notes.append(("error", "identification of %s sent %s is after the identification end %s (day %d)" % (
                    ident.name, ident.sent.isoformat(), ident_end.isoformat(), 45 + (ident.sent - ident_end).days)))
            elif ident.sent is not None:
                notes.append(("error", "identification of %s is not in writing" % ident.name))
            continue
        if ident.revoked_day is not None:
            if ident.revoked_written and ident.revoked_day <= ident_end:
                continue
            notes.append(("warning", "revocation ignored for %s: it must be in writing and dated on or before %s" % (ident.name, ident_end.isoformat())))
        counted.append(ident)
    total = sum((i.fmv for i in counted), ZERO)
    sold = sum((r.fmv for r in exchange.relinquished), ZERO)
    received = sum((i.fmv_received for i in counted if i.received is not None and i.received <= exchange_end), ZERO)
    rules: List[str] = []
    if len(counted) <= 3:
        rules.append("3-property")
    if total <= 2 * sold:
        rules.append("200%")
    if 100 * received >= 95 * total:
        rules.append("95%")
    if counted and not rules:
        notes.append(("error", "no identification rule is met (%d properties, identified %s vs 200%% of %s, received %s of %s): treated as no identification" % (
            len(counted), money(total), money(2 * sold), money(received), money(total))))
    standing = counted if rules or not counted else [i for i in counted if i.received is not None and i.received <= ident_end]
    return Identified(counted, rules if counted else [], standing, notes)
