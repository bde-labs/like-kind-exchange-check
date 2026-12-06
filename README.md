# like-kind-exchange-check

Recheck made-up section 1031 exchange deadlines and Form 8824 lines from local JSON.

[![Checks](https://github.com/bde-labs/like-kind-exchange-check/actions/workflows/checks.yml/badge.svg)](https://github.com/bde-labs/like-kind-exchange-check/actions/workflows/checks.yml) ![Python 3.9+](https://img.shields.io/badge/python-3.9%2B-blue) ![Zero Dependencies](https://img.shields.io/badge/dependencies-none-brightgreen) ![MIT License](https://img.shields.io/badge/license-MIT-green)

## Quickstart

Run directly with `uvx` or install with `pipx` (Python 3.9+, zero dependencies):

```sh
# Run without installing. Pass a file on your machine.
uvx --from git+https://github.com/bde-labs/like-kind-exchange-check like-kind-exchange-check path/to/exchange.json

# Or install as a CLI command, then pass a local file
pipx install git+https://github.com/bde-labs/like-kind-exchange-check
like-kind-exchange-check path/to/exchange.json

# Or clone the repository and run the module
git clone https://github.com/bde-labs/like-kind-exchange-check.git && cd like-kind-exchange-check
python3 -B -m like_kind_exchange_check samples/valid.json
```

A clean run of `samples/valid.json` ends with:

```
samples/valid.json:reg-1992 deadlines info: the return due date 1993-03-15 is the binding limit (180th day is 1993-05-15)
samples/valid.json:disaster deadlines info: disaster postponement: identification end 2026-12-31 moves to 2027-05-17
samples/valid.json:disaster deadlines info: disaster postponement: exchange end 2027-05-15 moves to 2027-09-12
samples/valid.json:disaster deadlines info: exchange end 2027-09-12 is a Sunday: no weekend rollover applied; FS-2008-18 says the limits cannot be extended except for presidentially declared disasters and does not mention weekends; section 7503 application disputed
samples/valid.json:reg-1992 summary: identification_end=1992-12-31 exchange_end=1993-03-15 rule=3-property
samples/valid.json:reg-1991 summary: identification_end=1991-07-01 exchange_end=1991-11-13 rule=none
samples/valid.json:ident-3 summary: identification_end=2026-12-01 exchange_end=2027-04-15 rule=3-property
samples/valid.json:ident-200 summary: identification_end=2026-12-01 exchange_end=2027-04-15 rule=200%
samples/valid.json:ident-revoked summary: identification_end=2026-12-01 exchange_end=2027-04-15 rule=3-property,200%
samples/valid.json:ident-95 summary: identification_end=2026-12-01 exchange_end=2027-04-15 rule=95%
samples/valid.json:ident-early summary: identification_end=2026-12-01 exchange_end=2027-04-15 rule=200%
samples/valid.json:disaster summary: identification_end=2027-05-17 exchange_end=2027-09-12 rule=none
samples/valid.json:taylor summary: identification_end=2026-12-01 exchange_end=2027-04-15 rule=none line15=40,000 line17=290,000 line18=170,000 line19=120,000 line20=40,000 line23=40,000 line24=80,000 line25=170,000
samples/valid.json:finley summary: identification_end=2026-12-01 exchange_end=2027-04-15 rule=none line15=30,000 line17=250,000 line18=175,000 line19=75,000 line20=30,000 line23=30,000 line24=45,000 line25=175,000
samples/valid.json:apartment-b summary: identification_end=2026-12-01 exchange_end=2027-04-15 rule=none line15=200,000 line17=800,000 line18=500,000 line19=300,000 line20=200,000 line23=200,000 line24=100,000 line25=500,000
files: 1, exchanges: 11, errors: 0, warnings: 0
```

An offline engineering demo that rechecks made-up section 1031 real estate exchanges: the 45-day and 180-day clock, the identification tests, the receipt of replacement property, and the Form 8824 gain and basis lines. It reads JSON files and writes nothing.

**This is a demo on made-up exchanges. It is not tax or legal advice and not a return-preparation tool.** `return_due_date` (with any extension actually obtained) and any disaster relief are inputs taken from IRS guidance; the tool does not compute them. Weekend and holiday rollover is not applied, and whether section 7503 applies to a 1031 deadline is disputed, so the tool only prints an `info`. Recapture (Form 8824 line 21) is an input. Section 121 and principal-residence fields are rejected.

## Run it

```
python3 -B -m like_kind_exchange_check [--json] FILE...
bash check
```

Each file is UTF-8 JSON, at most 200,000 bytes: `{"legal_holidays": [...], "exchanges": [...]}` with 1 to 100 exchanges. Each exchange has `id`, `relinquished` (`id`, `transfer_date`, `fmv`), `return_due_date`, optional `disaster` (`date`, `general_extension_end`, `affected`), `identifications` (`property`, `sent_date`, `written`, `fmv_at_id_end`, `revoked`, `received_date`, `fmv_at_receipt`, optional `fmv_at_exchange_end`), optional `stated_deadlines` and optional `form8824` (`inputs` and `stated` lines 15, 17, 18, 19, 20, 23, 24, 25). Amounts are whole numbers or decimal strings. Output is one line per finding, `<file>:<id> <check-id> <severity>: <message>`, then one `summary` line per exchange (the two deadlines, the identification rules met, the Form 8824 lines), then a totals line. Exit 1 if any `error`, else 0; exit 2 with one `error:` line on stderr for invalid input.

## What it checks

- **deadlines** (26 U.S.C. 1031(a)(3); 26 CFR 1.1031(k)-1(b)(2); Rev. Proc. 2018-58 section 17): the clock starts at the earliest transfer; identification ends 45 days later; the exchange ends 180 days later or on the return due date, whichever is first (`info` when the due date binds). An end on a Saturday, Sunday or `legal_holidays` date gets an `info`. A disaster postponement applies only when `affected` is true, every relinquished property was transferred on or before the disaster date and the deadline is on or after it: min(max(deadline + 120 days, general extension end), return due date, deadline + 1 year). Stated deadlines that differ are an `error`.
- **identification** (26 CFR 1.1031(k)-1(c)): an identification counts if it is written and sent by the identification end, or the property was received by then. A written revocation dated by the end removes a written identification, unless the property was already received by the identification end; other revocations emit a `warning` and are ignored. Rules: at most 3 properties; total fair market value at most 200% of the property sold; or the 95% rule (properties received by the exchange end are worth at least 95% of all identified properties valued at receipt or the exchange end, whichever comes first; `fmv_at_exchange_end` is required for any property not received by the exchange end to qualify under the 95% rule). With no rule met the identification is an `error` and only property received by the identification end stays valid.
- **receipt** (26 CFR 1.1031(k)-1(b)(1), (d)): property must be received by the exchange end and must be validly identified.
- **form-8824** (26 CFR 1.1031(d)-2; Form 8824 lines 15 to 25): cash received is boot that new debt never cancels; liabilities relieved are cancelled by liabilities assumed, cash paid and other property given. A stated line 15 equal to the symmetric netting is named as such.

Sources: https://www.law.cornell.edu/uscode/text/26/1031 . https://www.ecfr.gov/current/title-26/chapter-I/subchapter-A/part-1/subject-group-ECFRbf83dcc4bd89326/section-1.1031(k)-1 . https://www.irs.gov/pub/irs-pdf/i8824.pdf . IRS FS-2008-18 and its successor page, Like-Kind Exchanges - Real Estate Tax Tips: https://www.irs.gov/newsroom/like-kind-exchanges-under-irc-code-section-1031 . Rev. Proc. 2018-58: https://www.irs.gov/pub/irs-drop/rp-18-58.pdf .

Out of scope: Rev. Proc. 2018-58 section 17.03, like-kind status of property, qualified intermediaries, the related-party rule, multi-asset exchange groups, reverse exchanges, the section 121 overlay, lines 25a-c, and tax computation.

## Contributing

Bug reports and sanitized fixtures are welcome. Open an [issue](https://github.com/bde-labs/like-kind-exchange-check/issues) or start a [discussion](https://github.com/bde-labs/like-kind-exchange-check/discussions). Run `bash check` from the repository root to verify all tests offline.
