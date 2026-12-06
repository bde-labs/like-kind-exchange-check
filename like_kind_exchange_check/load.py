import json
from datetime import date
from decimal import Decimal, InvalidOperation
from typing import Any, Dict, List, Optional, Tuple

from .model import (
    FORM_INPUTS, FORM_LINES, MAX_EXCHANGES, MAX_ITEMS, ZERO,
    Disaster, Document, Exchange, Form, Ident, InputError, Relinquished,
)

NUMBER_CHARS = "0123456789."
ID_CHARS = "abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789-_."
OUT_OF_SCOPE = ("section_121", "principal_residence")


def number(value: Any, label: str, signed: bool = False) -> Decimal:
    text = value[1:] if signed and isinstance(value, str) and value.startswith("-") else value
    if isinstance(value, int) and not isinstance(value, bool):
        text = str(abs(value))
        value = str(value)
    if not isinstance(text, str) or not text or any(c not in NUMBER_CHARS for c in text) or text.count(".") > 1 or len(text) > 18:
        raise InputError("%s must be a number such as 100000 or 100000.50" % label)
    if value.startswith("-") and not signed:
        raise InputError("%s must not be negative" % label)
    try:
        return Decimal(str(value))
    except InvalidOperation:
        raise InputError("%s is not a number" % label)


def need(raw: Dict[str, Any], key: str) -> Any:
    if key not in raw:
        raise InputError("missing required key %s" % key)
    return raw[key]


def day_of(value: Any, label: str) -> date:
    if not isinstance(value, str) or len(value) != 10:
        raise InputError("%s must be an ISO date such as 2026-06-30" % label)
    try:
        return date.fromisoformat(value)
    except ValueError:
        raise InputError("%s is not a valid date" % label)


def maybe_day(raw: Dict[str, Any], key: str, label: str) -> Optional[date]:
    return day_of(raw[key], label) if raw.get(key) is not None else None


def flag(value: Any, label: str) -> bool:
    if not isinstance(value, bool):
        raise InputError("%s must be true or false" % label)
    return value


def only_keys(raw: Any, allowed: Tuple[str, ...], label: str) -> Dict[str, Any]:
    if not isinstance(raw, dict):
        raise InputError("%s must be an object" % label)
    for key in raw:
        if key in OUT_OF_SCOPE:
            raise InputError("%s is out of scope: the tool does not handle section 121 or principal residences" % key)
        if key not in allowed:
            raise InputError("unknown key %s in %s" % (key, label))
    return raw


def items(raw: Any, label: str, low: int, high: int) -> List[Any]:
    if not isinstance(raw, list) or not low <= len(raw) <= high:
        raise InputError("%s must be a list of %d to %d entries" % (label, low, high))
    return raw


def parse_relinquished(raw: Any, position: int) -> Relinquished:
    label = "relinquished[%d]" % position
    row = only_keys(raw, ("id", "transfer_date", "fmv"), label)
    return Relinquished(str(need(row, "id")), day_of(need(row, "transfer_date"), label + ".transfer_date"), number(need(row, "fmv"), label + ".fmv"))


def parse_ident(raw: Any, position: int) -> Ident:
    label = "identifications[%d]" % position
    row = only_keys(raw, ("property", "sent_date", "written", "fmv_at_id_end", "revoked", "received_date", "fmv_at_receipt", "fmv_at_exchange_end"), label)
    name = need(row, "property")
    if not isinstance(name, str) or not 1 <= len(name) <= 40 or any(c not in ID_CHARS for c in name):
        raise InputError("%s.property must be 1 to 40 letters, digits, dash, underscore or dot" % label)
    revoked = row.get("revoked")
    revoked_day, revoked_written = None, False
    if revoked is not None:
        part = only_keys(revoked, ("date", "written"), label + ".revoked")
        revoked_day, revoked_written = day_of(need(part, "date"), label + ".revoked.date"), flag(need(part, "written"), label + ".revoked.written")
    received = maybe_day(row, "received_date", label + ".received_date")
    paid = number(need(row, "fmv_at_receipt"), label + ".fmv_at_receipt") if received is not None else ZERO
    ex_end = number(row["fmv_at_exchange_end"], label + ".fmv_at_exchange_end") if row.get("fmv_at_exchange_end") is not None else None
    return Ident(name, maybe_day(row, "sent_date", label + ".sent_date"), flag(need(row, "written"), label + ".written"),
                 number(need(row, "fmv_at_id_end"), label + ".fmv_at_id_end"), revoked_day, revoked_written, received, paid, ex_end)


def parse_form(raw: Any, label: str) -> Form:
    part = only_keys(raw, ("inputs", "stated"), label)
    fields = only_keys(need(part, "inputs"), FORM_INPUTS, label + ".inputs")
    inputs = {key: number(fields.get(key, 0), "%s.inputs.%s" % (label, key)) for key in FORM_INPUTS}
    lines = only_keys(part.get("stated", {}), FORM_LINES, label + ".stated")
    return Form(inputs, {key: number(value, "%s.stated.%s" % (label, key), True) for key, value in lines.items()})


def parse_exchange(raw: Any, position: int) -> Exchange:
    label = "exchanges[%d]" % position
    row = only_keys(raw, ("id", "relinquished", "return_due_date", "disaster", "identifications", "stated_deadlines", "form8824"), label)
    name = need(row, "id")
    if not isinstance(name, str) or not 1 <= len(name) <= 40 or any(c not in ID_CHARS for c in name):
        raise InputError("%s needs an id of 1 to 40 letters, digits, dash, underscore or dot" % label)
    try:
        sold = [parse_relinquished(r, i) for i, r in enumerate(items(need(row, "relinquished"), "relinquished", 1, MAX_ITEMS))]
        due = day_of(need(row, "return_due_date"), "return_due_date")
        disaster = None
        if row.get("disaster") is not None:
            part = only_keys(row["disaster"], ("date", "general_extension_end", "affected"), "disaster")
            disaster = Disaster(day_of(need(part, "date"), "disaster.date"), day_of(need(part, "general_extension_end"), "disaster.general_extension_end"),
                                flag(need(part, "affected"), "disaster.affected"))
        idents = [parse_ident(r, i) for i, r in enumerate(items(row.get("identifications", []), "identifications", 0, MAX_ITEMS))]
        for ident in idents:
            if ident.sent is None and ident.received is None and ident.written:
                raise InputError("identification %s needs a sent_date or a received_date" % ident.name)
        stated = only_keys(row.get("stated_deadlines", {}), ("identification_end", "exchange_end"), "stated_deadlines")
        form = parse_form(row["form8824"], "form8824") if row.get("form8824") is not None else None
        return Exchange(name, sold, due, disaster, idents, maybe_day(stated, "identification_end", "stated_deadlines.identification_end"),
                        maybe_day(stated, "exchange_end", "stated_deadlines.exchange_end"), form)
    except InputError as problem:
        raise InputError("exchange %s: %s" % (name, problem))


def parse_document(data: bytes) -> Document:
    try:
        raw = json.loads(data.decode("utf-8"))
    except (UnicodeDecodeError, ValueError, RecursionError):
        raise InputError("not valid UTF-8 JSON")
    top = only_keys(raw, ("legal_holidays", "exchanges"), "the document")
    holidays = {day_of(h, "legal_holidays entry") for h in items(top.get("legal_holidays", []), "legal_holidays", 0, 500)}
    exchanges = [parse_exchange(e, i) for i, e in enumerate(items(need(top, "exchanges"), "exchanges", 1, MAX_EXCHANGES))]
    if len({e.id for e in exchanges}) != len(exchanges):
        raise InputError("duplicate exchange id")
    return Document(holidays, exchanges)
