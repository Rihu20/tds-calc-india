"""``tds-calc single|bulk|interest|late-fee``"""

from __future__ import annotations

import argparse
import sys
from datetime import date
from typing import List, Optional

from . import __version__
from .bulk import process_file
from .calc import compute_tds, to_date
from .interest import interest_201, late_fee_234e


def main(argv: Optional[List[str]] = None) -> int:
    p = argparse.ArgumentParser(prog="tds-calc", description="Indian TDS calculator (sections, thresholds, 206AA, interest).")
    p.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    sub = p.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("single", help="TDS on one payment")
    s.add_argument("amount")
    s.add_argument("--section", required=True)
    s.add_argument("--pan")
    s.add_argument("--date", help="Payment date YYYY-MM-DD (default today)")
    s.add_argument("--ignore-threshold", action="store_true")
    b = sub.add_parser("bulk", help="Excel/CSV payment register -> working workbook")
    b.add_argument("file")
    b.add_argument("--out", default="tds_working.xlsx")
    b.add_argument("--as-of", help="Date for interest on unpaid TDS (default today)")
    b.add_argument("--sheet")
    i = sub.add_parser("interest", help="Sec 201(1A) interest")
    i.add_argument("--tds", required=True)
    i.add_argument("--deductible", required=True, help="Date TDS was deductible")
    i.add_argument("--deducted", help="TDS actually deducted (default: full)")
    i.add_argument("--deduction-date")
    i.add_argument("--deposit-date")
    f = sub.add_parser("late-fee", help="Sec 234E late fee")
    f.add_argument("--tds", required=True, help="TDS amount in the statement")
    f.add_argument("--due", required=True)
    f.add_argument("--filed", required=True)
    a = p.parse_args(argv)

    try:
        if a.cmd == "single":
            r = compute_tds(a.amount, a.section, pan=a.pan, on=a.date, ignore_threshold=a.ignore_threshold)
            print(f"TDS: Rs {r.tds}  (rate {r.rate}% on {r.base})")
            for line in r.explanation + r.warnings:
                print(f"  - {line}")
        elif a.cmd == "bulk":
            res = process_file(a.file, a.out, as_of=a.as_of, sheet=a.sheet)
            print(f"{len(res.rows)} payments: total TDS Rs {res.total_tds}, interest Rs {res.total_interest}")
            for w in sorted({w for r in res.rows for w in r.warnings}):
                print(f"  warning: {w}")
            print(f"Working written to {a.out}")
        elif a.cmd == "interest":
            res = interest_201(a.tds, to_date(a.deductible), a.deducted,
                               to_date(a.deduction_date) if a.deduction_date else None,
                               to_date(a.deposit_date) if a.deposit_date else None, as_of=date.today())
            print(f"Interest u/s 201(1A): Rs {res.total}")
            for line in res.explanation:
                print(f"  - {line}")
        else:
            fee = late_fee_234e(a.tds, to_date(a.due), to_date(a.filed))
            print(f"Late fee u/s 234E: Rs {fee['fee']} ({fee['days_late']} days"
                  + (", capped at TDS amount)" if fee["capped"] else ")"))
    except (ValueError, KeyError, FileNotFoundError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    print("Verify rates/thresholds with the Income-tax Act and CBDT notifications before relying on this.")
    return 0


if __name__ == "__main__":  # pragma: no cover
    sys.exit(main())
