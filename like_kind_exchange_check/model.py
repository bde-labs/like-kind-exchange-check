from datetime import date
from decimal import Decimal
from typing import Dict, List, NamedTuple, Optional, Set, Tuple

ZERO = Decimal(0)
MAX_FILE_BYTES = 200000
MAX_EXCHANGES = 100
MAX_ITEMS = 50
FORM_INPUTS = (
    "basis_given", "fmv_like_kind_received", "cash_received", "other_property_received_fmv", "liabilities_relieved",
    "liabilities_assumed", "cash_paid", "other_property_given_fmv", "exchange_expenses", "recapture_line21",
)
FORM_LINES = ("15", "17", "18", "19", "20", "23", "24", "25")


class InputError(Exception):
    pass


class Relinquished(NamedTuple):
    id: str
    day: date
    fmv: Decimal


class Disaster(NamedTuple):
    day: date
    general_end: date
    affected: bool


class Ident(NamedTuple):
    name: str
    sent: Optional[date]
    written: bool
    fmv: Decimal
    revoked_day: Optional[date]
    revoked_written: bool
    received: Optional[date]
    fmv_received: Decimal
    fmv_exchange_end: Optional[Decimal] = None


class Form(NamedTuple):
    inputs: Dict[str, Decimal]
    stated: Dict[str, Decimal]


class Exchange(NamedTuple):
    id: str
    relinquished: List[Relinquished]
    due: date
    disaster: Optional[Disaster]
    idents: List[Ident]
    stated_id_end: Optional[date]
    stated_ex_end: Optional[date]
    form: Optional[Form]


class Document(NamedTuple):
    holidays: Set[date]
    exchanges: List[Exchange]


class Finding(NamedTuple):
    file: str
    exchange: str
    check: str
    severity: str
    message: str


class Result(NamedTuple):
    findings: List[Finding]
    summary: List[Tuple[str, str]]
