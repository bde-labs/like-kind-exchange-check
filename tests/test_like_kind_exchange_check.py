import io
import json
import os
import unittest
from typing import Any, Dict, List, Optional, Tuple

from like_kind_exchange_check.checks import check_exchange
from like_kind_exchange_check.cli import main
from like_kind_exchange_check.load import parse_document
from like_kind_exchange_check.model import Finding, Result

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SAMPLES = os.path.join(ROOT, "samples")


def ident(name: str, fmv: str, sent: Optional[str] = "2026-11-20", written: bool = True, revoked: Optional[Dict[str, Any]] = None,
          received: Optional[str] = None, got: Optional[str] = None, ex_end: Optional[str] = None) -> Dict[str, Any]:
    row: Dict[str, Any] = {"property": name, "sent_date": sent, "written": written, "fmv_at_id_end": fmv, "revoked": revoked}
    if received:
        row["received_date"] = received
        row["fmv_at_receipt"] = got or fmv
    if ex_end is not None:
        row["fmv_at_exchange_end"] = ex_end
    return row


def exchange(start: str = "2026-10-17", due: str = "2027-04-15", **kw: Any) -> Dict[str, Any]:
    row: Dict[str, Any] = {"id": "X-1", "relinquished": [{"id": "R-1", "transfer_date": start, "fmv": "100000"}], "return_due_date": due, "identifications": []}
    row.update(kw)
    return row


def form(basis: str, got: str, **kw: str) -> Dict[str, Any]:
    names = {"cash": "cash_received", "other": "other_property_received_fmv", "relieved": "liabilities_relieved", "assumed": "liabilities_assumed",
             "paid": "cash_paid", "given": "other_property_given_fmv", "exp": "exchange_expenses", "line21": "recapture_line21"}
    inputs = {"basis_given": basis, "fmv_like_kind_received": got}
    stated = {}
    for key, value in kw.items():
        if key in names:
            inputs[names[key]] = value
        else:
            stated[key.lstrip("l")] = value
    return {"inputs": inputs, "stated": stated}


def payload(rows: List[Dict[str, Any]], holidays: Optional[List[str]] = None) -> bytes:
    return json.dumps({"legal_holidays": holidays or [], "exchanges": rows}).encode("utf-8")


def check(row: Dict[str, Any], holidays: Optional[List[str]] = None) -> Result:
    document = parse_document(payload([row], holidays))
    return check_exchange("t.json", document, document.exchanges[0])


def summary(result: Result) -> Dict[str, str]:
    return dict(result.summary)


def ends(row: Dict[str, Any]) -> Tuple[str, str]:
    figures = summary(check(row))
    return figures["identification_end"], figures["exchange_end"]


def of(result: Result, check_id: str, severity: str) -> List[Finding]:
    return [f for f in result.findings if f.check == check_id and f.severity == severity]


def lines(row: Dict[str, Any]) -> List[str]:
    figures = summary(check(row))
    return [figures["line" + n] for n in ("15", "17", "18", "19", "20", "23", "24", "25")]


def run(data: bytes, *flags: str) -> Tuple[int, str, str]:
    out, err = io.StringIO(), io.StringIO()
    code = main(list(flags) + ["t.json"], out, err, lambda path: data)
    return code, out.getvalue(), err.getvalue()


def sample(name: str) -> bytes:
    with open(os.path.join(SAMPLES, name), "rb") as handle:
        return handle.read()


class DeadlineTests(unittest.TestCase):
    def test_return_due_date_binds_1992(self) -> None:
        row = exchange("1992-11-16", "1993-03-15")
        self.assertEqual(ends(row), ("1992-12-31", "1993-03-15"))
        found = of(check(row), "deadlines", "info")
        self.assertEqual(len(found), 1)
        self.assertIn("binding limit", found[0].message)

    def test_saturday_end_is_info(self) -> None:
        row = exchange("1992-11-16", "1993-09-15")
        self.assertEqual(ends(row), ("1992-12-31", "1993-05-15"))
        found = of(check(row), "deadlines", "info")
        self.assertEqual(len(found), 1)
        self.assertIn("is a Saturday: no weekend rollover applied", found[0].message)

    def test_1991_example(self) -> None:
        self.assertEqual(ends(exchange("1991-05-17", "1992-04-15")), ("1991-07-01", "1991-11-13"))

    def test_clock_starts_at_earliest_sale(self) -> None:
        row = exchange(due="2027-04-15")
        row["relinquished"] = [{"id": "R-1", "transfer_date": "2026-06-30", "fmv": "50000"}, {"id": "R-2", "transfer_date": "2026-07-15", "fmv": "50000"}]
        self.assertEqual(ends(row), ("2026-08-14", "2026-12-27"))
        found = of(check(row), "deadlines", "info")
        self.assertEqual(len(found), 1)
        self.assertIn("is a Sunday", found[0].message)

    def test_180th_day_equals_due_date(self) -> None:
        row = exchange("2026-10-17")
        self.assertEqual(ends(row), ("2026-12-01", "2027-04-15"))
        self.assertEqual(of(check(row), "deadlines", "info"), [])

    def test_due_date_cuts_the_180th_day(self) -> None:
        row = exchange("2026-10-18")
        self.assertEqual(ends(row), ("2026-12-02", "2027-04-15"))
        self.assertIn("180th day is 2027-04-16", of(check(row), "deadlines", "info")[0].message)

    def test_stated_identification_end_wrong(self) -> None:
        found = of(check(exchange("2026-10-18", stated_deadlines={"identification_end": "2026-12-03"})), "deadlines", "error")
        self.assertEqual(len(found), 1)
        self.assertIn("expected 2026-12-02", found[0].message)

    def test_stated_exchange_end_right(self) -> None:
        self.assertEqual(of(check(exchange(stated_deadlines={"exchange_end": "2027-04-15"})), "deadlines", "error"), [])

    def test_holiday_end_is_info(self) -> None:
        found = of(check(exchange(), ["2026-12-01"]), "deadlines", "info")
        self.assertEqual(len(found), 1)
        self.assertIn("is a holiday", found[0].message)


class DisasterTests(unittest.TestCase):
    def disaster(self, due: str, day: str = "2026-12-10", affected: bool = True, start: str = "2026-11-16") -> Tuple[str, str]:
        return ends(exchange(start, due, disaster={"date": day, "general_extension_end": "2027-05-17", "affected": affected}))

    def test_postpones_both_deadlines(self) -> None:
        self.assertEqual(self.disaster("2027-10-15"), ("2027-05-17", "2027-09-12"))

    def test_capped_by_the_return_due_date(self) -> None:
        self.assertEqual(self.disaster("2027-04-15"), ("2027-04-15", "2027-04-15"))

    def test_deadline_before_the_disaster_is_unchanged(self) -> None:
        self.assertEqual(self.disaster("2027-10-15", "2027-01-05"), ("2026-12-31", "2027-09-12"))

    def test_not_affected_is_unchanged(self) -> None:
        row = exchange("2026-11-16", "2027-10-15", disaster={"date": "2026-12-10", "general_extension_end": "2027-05-17", "affected": False})
        self.assertEqual(ends(row), ("2026-12-31", "2027-05-15"))
        self.assertIn("no change", of(check(row), "deadlines", "info")[0].message)

    def test_transfer_after_the_disaster_is_unchanged(self) -> None:
        self.assertEqual(self.disaster("2027-10-15", "2026-11-01"), ("2026-12-31", "2027-05-15"))


class IdentificationTests(unittest.TestCase):
    def rules(self, *idents: Dict[str, Any]) -> Tuple[str, int]:
        result = check(exchange(identifications=list(idents)))
        return summary(result)["rule"], len(of(result, "identification", "error"))

    def test_three_property_rule(self) -> None:
        self.assertEqual(self.rules(ident("H", "75000"), ident("J", "100000"), ident("K", "125000")), ("3-property", 0))

    def test_200_percent_rule(self) -> None:
        self.assertEqual(self.rules(ident("L", "30000"), ident("M", "40000"), ident("N", "50000"), ident("P", "60000")), ("200%", 0))

    def test_written_revocation_counts(self) -> None:
        revoked = {"date": "2026-11-25", "written": True}
        found = self.rules(ident("Q", "50000", revoked=revoked), ident("R", "50000", revoked=revoked), ident("S", "50000"), ident("T", "50000"), ident("U", "50000"))
        self.assertEqual(found, ("3-property, 200%", 0))

    def test_oral_revocation_is_ignored_and_no_rule_is_met(self) -> None:
        oral = {"date": "2026-11-25", "written": False}
        result = check(exchange(identifications=[ident("V", "50000", revoked=oral, ex_end="50000"), ident("W", "70000", revoked=oral, ex_end="70000"),
                                                 ident("Y", "90000", received="2027-03-01"), ident("Z", "100000", received="2027-03-01")]))
        self.assertEqual(len(of(result, "identification", "warning")), 2)
        found = of(result, "identification", "error")
        self.assertEqual(len(found), 1)
        self.assertIn("identified 310,000 vs 200% of 200,000, received 190,000 of 310,000", found[0].message)
        self.assertEqual(summary(result)["rule"], "none")

    def test_late_written_revocation_is_ignored(self) -> None:
        late = {"date": "2026-12-02", "written": True}
        result = check(exchange(identifications=[ident("Q", "50000", revoked=late)]))
        self.assertEqual(len(of(result, "identification", "warning")), 1)

    def test_95_percent_rule_exactly(self) -> None:
        self.assertEqual(self.rules(ident("A", "209000", received="2027-02-01"), ident("B", "5000", ex_end="5000"), ident("C", "3000", ex_end="3000"), ident("D", "3000", ex_end="3000")), ("95%", 0))

    def test_95_percent_rule_one_dollar_short(self) -> None:
        self.assertEqual(self.rules(ident("A", "209000", received="2027-02-01", got="208999"), ident("B", "5000", ex_end="5000"), ident("C", "3000", ex_end="3000"), ident("D", "3000", ex_end="3000")), ("none", 1))

    def test_95_percent_rule_requires_exchange_end_fmv_for_unreceived_properties(self) -> None:
        missing = check(exchange(identifications=[
            ident("A", "209000", received="2027-02-01", got="209000"),
            ident("B", "5000", ex_end="5000"),
            ident("C", "3000"),
            ident("D", "3000"),
        ]))
        self.assertEqual(summary(missing)["rule"], "none")
        errs = of(missing, "identification", "error")
        self.assertEqual(len(errs), 1)
        self.assertIn("95% rule cannot be evaluated without fmv_at_exchange_end for C, D", errs[0].message)
        # Non-determinative case: 3-property rule already passes without fmv_at_exchange_end.
        passes_three = check(exchange(identifications=[
            ident("A", "209000", received="2027-02-01", got="209000"),
            ident("B", "5000"),
        ]))
        self.assertEqual(summary(passes_three)["rule"], "3-property")
        self.assertEqual(of(passes_three, "identification", "error"), [])

    def test_95_percent_rule_uses_receipt_and_exchange_end_valuations(self) -> None:
        all_received_drop = check(exchange(identifications=[
            ident("A", "100000", received="2027-02-01", got="50000"),
            ident("B", "100000", received="2027-02-02", got="50000"),
            ident("C", "100000", received="2027-02-03", got="50000"),
            ident("D", "100000", received="2027-02-04", got="50000"),
        ]))
        self.assertEqual(summary(all_received_drop)["rule"], "95%")
        self.assertEqual(of(all_received_drop, "identification", "error"), [])
        self.assertEqual(of(all_received_drop, "receipt", "error"), [])

        # Unreceived property appreciation at exchange end fails the 95% denominator.
        unreceived_up = check(exchange(identifications=[
            ident("A", "209000", received="2027-02-01", got="209000"),
            ident("B", "5000", ex_end="15000"),
            ident("C", "3000", ex_end="3000"),
            ident("D", "3000", ex_end="3000"),
        ]))
        self.assertEqual(summary(unreceived_up)["rule"], "none")
        errs = of(unreceived_up, "identification", "error")
        self.assertEqual(len(errs), 1)
        self.assertIn("received 209,000 of 230,000", errs[0].message)

        # Unreceived property depreciation at exchange end allows the 95% test to pass.
        self.assertEqual(self.rules(
            ident("A", "190000", received="2027-02-01", got="190000"),
            ident("B", "20000", ex_end="4000"),
            ident("C", "20000", ex_end="3000"),
            ident("D", "20000", ex_end="3000"),
        ), ("95%", 0))

        # Property received after exchange_end uses exchange-end FMV (earlier date) in the 95% denominator.
        late_prop = check(exchange(identifications=[
            ident("A", "190000", received="2027-02-01", got="190000"),
            ident("B", "20000", ex_end="2000"),
            ident("C", "20000", ex_end="3000"),
            ident("D", "20000", received="2027-04-16", got="50000", ex_end="5000"),
        ]))
        self.assertEqual(summary(late_prop)["rule"], "95%")
        self.assertEqual(of(late_prop, "identification", "error"), [])

    def test_early_receipt_counts_and_200_percent_is_exact(self) -> None:
        found = self.rules(ident("Y", "50000", sent=None, written=False, received="2026-11-10"), ident("B", "50000"), ident("C", "50000"), ident("D", "50000"))
        self.assertEqual(found, ("200%", 0))

    def test_early_receipt_stays_valid_when_no_rule_is_met(self) -> None:
        result = check(exchange(identifications=[ident("Y", "150000", sent=None, written=False, received="2026-11-10"), ident("B", "100000"), ident("C", "100000"), ident("D", "100000")]))
        self.assertEqual(len(of(result, "identification", "error")), 1)
        self.assertEqual(of(result, "receipt", "error"), [])

    def test_early_receipt_preserved_despite_written_revocation(self) -> None:
        revoked = {"date": "2026-11-25", "written": True}
        result = check(exchange(identifications=[ident("Y", "100000", sent="2026-11-05", written=True, revoked=revoked, received="2026-11-10")]))
        self.assertEqual(summary(result)["rule"], "3-property, 200%, 95%")
        self.assertEqual(of(result, "identification", "error"), [])
        self.assertEqual(of(result, "identification", "warning"), [])
        self.assertEqual(of(result, "receipt", "error"), [])

        # Also stays valid and counted even when other properties cause all rules to fail.
        exceed = check(exchange(identifications=[
            ident("Y", "150000", sent="2026-11-05", written=True, revoked=revoked, received="2026-11-10"),
            ident("B", "100000"),
            ident("C", "100000"),
            ident("D", "100000"),
        ]))
        self.assertEqual(len(of(exceed, "identification", "error")), 1)
        self.assertEqual(of(exceed, "receipt", "error"), [])

    def test_early_receipt_invalid_revocations_still_warn(self) -> None:
        for bad_rev in ({"date": "2026-11-25", "written": False}, {"date": "2026-12-02", "written": True}):
            result = check(exchange(identifications=[ident("Y", "100000", sent="2026-11-05", written=True, revoked=bad_rev, received="2026-11-10")]))
            self.assertEqual(summary(result)["rule"], "3-property, 200%, 95%")
            self.assertEqual(of(result, "identification", "error"), [])
            self.assertEqual(len(of(result, "identification", "warning")), 1)
            self.assertEqual(of(result, "receipt", "error"), [])

    def test_identification_on_day_46(self) -> None:
        result = check(exchange(identifications=[ident("H", "100000", sent="2026-12-02")]))
        found = of(result, "identification", "error")
        self.assertEqual(len(found), 1)
        self.assertIn("(day 46)", found[0].message)

    def test_identification_on_day_45(self) -> None:
        self.assertEqual(self.rules(ident("H", "100000", sent="2026-12-01")), ("3-property, 200%", 0))

    def test_unwritten_identification(self) -> None:
        result = check(exchange(identifications=[ident("H", "100000", written=False)]))
        self.assertIn("not in writing", of(result, "identification", "error")[0].message)


class ReceiptTests(unittest.TestCase):
    def test_received_after_the_exchange_end(self) -> None:
        found = of(check(exchange(identifications=[ident("H", "100000", received="2027-04-16")])), "receipt", "error")
        self.assertEqual(len(found), 1)
        self.assertIn("after the exchange end 2027-04-15", found[0].message)

    def test_received_on_the_exchange_end(self) -> None:
        self.assertEqual(of(check(exchange(identifications=[ident("H", "100000", received="2027-04-15")])), "receipt", "error"), [])

    def test_received_property_never_identified(self) -> None:
        found = of(check(exchange(identifications=[ident("K", "100000", sent=None, written=False, received="2027-02-01")])), "receipt", "error")
        self.assertEqual(len(found), 1)
        self.assertIn("received property not identified: K", found[0].message)


class Form8824Tests(unittest.TestCase):
    def test_taylor(self) -> None:
        row = exchange(form8824=form("100000", "250000", cash="40000", relieved="80000", assumed="150000"))
        self.assertEqual(lines(row), ["40,000", "290,000", "170,000", "120,000", "40,000", "40,000", "80,000", "170,000"])

    def test_taylor_symmetric_netting_is_named(self) -> None:
        row = exchange(form8824=form("100000", "250000", cash="40000", relieved="80000", assumed="150000", l15="0"))
        found = of(check(row), "form-8824", "error")
        self.assertEqual(len(found), 1)
        self.assertIn("cash boot offset by new debt; 1.1031(d)-2 Example 2(c) forbids this", found[0].message)

    def test_finley(self) -> None:
        row = exchange(form8824=form("175000", "220000", relieved="150000", assumed="80000", paid="40000"))
        self.assertEqual(lines(row), ["30,000", "250,000", "175,000", "75,000", "30,000", "30,000", "45,000", "175,000"])

    def test_apartment_house_b(self) -> None:
        row = exchange(form8824=form("500000", "600000", cash="50000", relieved="150000"))
        self.assertEqual(lines(row), ["200,000", "800,000", "500,000", "300,000", "200,000", "200,000", "100,000", "500,000"])

    def test_taylor_with_expenses(self) -> None:
        row = exchange(form8824=form("100000", "250000", cash="40000", relieved="80000", assumed="150000", exp="5000"))
        self.assertEqual(lines(row), ["35,000", "285,000", "170,000", "115,000", "35,000", "35,000", "80,000", "170,000"])

    def test_finley_with_expenses_over_boot(self) -> None:
        row = exchange(form8824=form("175000", "220000", relieved="150000", assumed="80000", paid="40000", exp="40000"))
        self.assertEqual(lines(row), ["0", "220,000", "185,000", "35,000", "0", "0", "35,000", "185,000"])

    def test_taylor_with_recapture_below_the_gain(self) -> None:
        row = exchange(form8824=form("100000", "250000", cash="40000", relieved="80000", assumed="150000", line21="35000"))
        self.assertEqual(lines(row)[5:7], ["40,000", "80,000"])

    def test_taylor_with_recapture_above_the_gain(self) -> None:
        row = exchange(form8824=form("100000", "250000", cash="40000", relieved="80000", assumed="150000", line21="50000"))
        self.assertEqual(lines(row)[5:], ["50,000", "70,000", "180,000"])

    def test_loss_exchange(self) -> None:
        row = exchange(form8824=form("300000", "250000"))
        self.assertEqual(lines(row), ["0", "250,000", "300,000", "-50,000", "0", "0", "-50,000", "300,000"])

    def test_wrong_stated_line_is_error(self) -> None:
        row = exchange(form8824=form("100000", "250000", cash="40000", relieved="80000", assumed="150000", l24="90000"))
        found = of(check(row), "form-8824", "error")
        self.assertEqual(len(found), 1)
        self.assertIn("stated line 24 90,000 differs from expected 80,000", found[0].message)

    def test_correct_stated_lines_are_clean(self) -> None:
        row = exchange(form8824=form("100000", "250000", cash="40000", relieved="80000", assumed="150000", l15="40000", l17="290000", l25="170000"))
        self.assertEqual(of(check(row), "form-8824", "error"), [])


class InputTests(unittest.TestCase):
    def bad(self, data: bytes) -> str:
        code, out, err = run(data)
        self.assertEqual((code, out), (2, ""))
        return err

    def test_invalid_json(self) -> None:
        self.assertIn("t.json", self.bad(b"{not json"))

    def test_missing_return_due_date(self) -> None:
        row = exchange()
        del row["return_due_date"]
        self.assertIn("return_due_date", self.bad(payload([row])))

    def test_negative_fmv(self) -> None:
        row = exchange()
        row["relinquished"][0]["fmv"] = "-1"
        self.assertIn("fmv", self.bad(payload([row])))

    def test_negative_fmv_at_exchange_end(self) -> None:
        row = exchange(identifications=[ident("A", "100000", ex_end="-1")])
        self.assertIn("fmv_at_exchange_end", self.bad(payload([row])))

    def test_section_121_field(self) -> None:
        self.assertIn("section_121", self.bad(payload([exchange(section_121=True)])))

    def test_empty_relinquished_list(self) -> None:
        self.assertIn("relinquished", self.bad(payload([exchange(relinquished=[])])))

    def test_unparseable_date(self) -> None:
        self.assertIn("transfer_date", self.bad(payload([exchange("2026-02-30")])))

    def test_unknown_key(self) -> None:
        self.assertIn("surprise", self.bad(payload([exchange(surprise=1)])))

    def test_no_files_is_usage_error(self) -> None:
        out, err = io.StringIO(), io.StringIO()
        self.assertEqual(main([], out, err), 2)
        self.assertIn("FILE", err.getvalue())


class SampleTests(unittest.TestCase):
    def test_valid_sample_exits_0(self) -> None:
        code, out, err = run(sample("valid.json"))
        self.assertEqual((code, err), (0, ""))
        self.assertIn("files: 1, exchanges: 11, errors: 0, warnings: 0", out)
        self.assertIn("taylor summary: identification_end=2026-12-01 exchange_end=2027-04-15 rule=none line15=40,000", out)

    def test_fail_sample_exits_1(self) -> None:
        code, out, err = run(sample("fail.json"))
        self.assertEqual((code, err), (1, ""))
        self.assertIn("errors: 11, warnings: 2", out)
        for text in ("deadlines error", "identification error", "receipt error", "form-8824 error", "(day 46)", "forbids this"):
            self.assertIn(text, out)

    def test_json_output(self) -> None:
        code, out, err = run(sample("fail.json"), "--json")
        data = json.loads(out)
        self.assertEqual(code, 1)
        self.assertEqual(sorted(data), ["exchanges", "findings", "summary"])
        self.assertEqual(len(data["exchanges"]), 7)


if __name__ == "__main__":
    unittest.main()
