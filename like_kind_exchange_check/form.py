from decimal import Decimal
from typing import Dict, List, Tuple

from .model import ZERO, FORM_LINES, Form


def lines(inputs: Dict[str, Decimal]) -> Dict[str, Decimal]:
    relieved, assumed = inputs["liabilities_relieved"], inputs["liabilities_assumed"]
    given = assumed + inputs["cash_paid"] + inputs["other_property_given_fmv"]
    boot = inputs["cash_received"] + inputs["other_property_received_fmv"] + max(ZERO, relieved - given)
    expenses = inputs["exchange_expenses"]
    line15 = max(ZERO, boot - expenses)
    unused = max(ZERO, expenses - boot)
    line18 = inputs["basis_given"] + unused + max(ZERO, given - relieved)
    line17 = line15 + inputs["fmv_like_kind_received"]
    line19 = line17 - line18
    line20 = max(ZERO, min(line15, line19))
    line21 = inputs["recapture_line21"]
    line23 = line21 + max(ZERO, line20 - line21)
    return {"15": line15, "17": line17, "18": line18, "19": line19, "20": line20, "23": line23, "24": line19 - line23, "25": line18 + line23 - line15}


def symmetric(inputs: Dict[str, Decimal]) -> Decimal:
    net = (inputs["cash_received"] + inputs["other_property_received_fmv"] + inputs["liabilities_relieved"] - inputs["liabilities_assumed"]
           - inputs["cash_paid"] - inputs["other_property_given_fmv"] - inputs["exchange_expenses"])
    return max(ZERO, net)
