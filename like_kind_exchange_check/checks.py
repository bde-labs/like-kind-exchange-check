from typing import List, Tuple

from .calc import deadlines, money
from .form import lines, symmetric
from .identify import evaluate
from .model import FORM_LINES, Document, Exchange, Finding, Result


def check_exchange(path: str, document: Document, exchange: Exchange) -> Result:
    out: List[Finding] = []

    def add(check: str, severity: str, message: str) -> None:
        out.append(Finding(path, exchange.id, check, severity, message))

    dates = deadlines(exchange, document.holidays)
    for severity, message in dates.notes:
        add("deadlines", severity, message)
    for name, expected, stated in (("identification_end", dates.ident_end, exchange.stated_id_end), ("exchange_end", dates.exchange_end, exchange.stated_ex_end)):
        if stated is not None and stated != expected:
            add("deadlines", "error", "stated %s %s differs from expected %s (start %s)" % (name, stated.isoformat(), expected.isoformat(), dates.start.isoformat()))
    found = evaluate(exchange, dates.ident_end, dates.exchange_end)
    for severity, message in found.notes:
        add("identification", severity, message)
    names = {i.name for i in found.standing}
    for ident in exchange.idents:
        if ident.received is None:
            continue
        if ident.received > dates.exchange_end:
            add("receipt", "error", "%s received %s is after the exchange end %s" % (ident.name, ident.received.isoformat(), dates.exchange_end.isoformat()))
        elif ident.name not in names:
            add("receipt", "error", "received property not identified: %s" % ident.name)
    summary: List[Tuple[str, str]] = [
        ("identification_end", dates.ident_end.isoformat()), ("exchange_end", dates.exchange_end.isoformat()),
        ("rule", ", ".join(found.rules) if found.rules else "none"),
    ]
    if exchange.form is not None:
        computed = lines(exchange.form.inputs)
        for key in FORM_LINES:
            summary.append(("line" + key, money(computed[key])))
            stated = exchange.form.stated.get(key)
            if stated is None or stated == computed[key]:
                continue
            hint = ""
            if key == "15" and stated == symmetric(exchange.form.inputs):
                hint = "; cash boot offset by new debt; 1.1031(d)-2 Example 2(c) forbids this"
            add("form-8824", "error", "stated line %s %s differs from expected %s%s" % (key, money(stated), money(computed[key]), hint))
    return Result(out, summary)
