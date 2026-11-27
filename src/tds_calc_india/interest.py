"""Sec 201(1A) interest, payment due dates and Sec 234E late fee."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date
from decimal import Decimal
from typing import Any, Dict, List, Optional

from .rules import rules_for

ZERO = Decimal("0")


def months_between(start: date, end: date, mode: str = "calendar") -> int:
    """Number of months "or part of a month" from ``start`` to ``end``.

    * ``calendar`` (TRACES/CPC practice): every calendar month touched counts,
      e.g. 25-Apr to 8-May = 2 months.
    * ``period``: months counted from the start date, a part month counts as one,
      e.g. 25-Apr to 8-May = 1 month, 25-Apr to 25-May = 2 months.
    """
    if end < start:
        return 0
    diff = (end.year - start.year) * 12 + (end.month - start.month)
    if mode == "calendar":
        return diff + 1
    if mode == "period":
        return diff + (1 if end.day >= start.day else 0)
    raise ValueError("mode must be 'calendar' or 'period'")


def payment_due_date(deduction_date: date, rules: Optional[Dict[str, Any]] = None) -> date:
    """Due date to deposit TDS deducted on ``deduction_date`` (7th of next month; March -> 30 April)."""
    rs = rules or rules_for(deduction_date)[0]
    cfg = rs["payment_due"]
    if deduction_date.month == 3:
        return date(deduction_date.year, cfg["march_due"]["month"], cfg["march_due"]["day"])
    y, m = (deduction_date.year + 1, 1) if deduction_date.month == 12 else (deduction_date.year, deduction_date.month + 1)
    return date(y, m, cfg["day"])


@dataclass
class InterestResult:
    not_deducted: Decimal = ZERO
    late_payment: Decimal = ZERO
    explanation: List[str] = field(default_factory=list)

    @property
    def total(self) -> Decimal:
        return self.not_deducted + self.late_payment


def interest_201(
    tds_required: Any,
    deductible_date: date,
    tds_deducted: Any = None,
    deduction_date: Optional[date] = None,
    deposit_date: Optional[date] = None,
    as_of: Optional[date] = None,
    rules: Optional[Dict[str, Any]] = None,
) -> InterestResult:
    """Sec 201(1A) interest.

    (i) 1% per month on TDS not deducted / short deducted, from the date it was
        deductible to the date actually deducted (or ``as_of`` if still not deducted).
    (ii) 1.5% per month on TDS deducted but deposited after the due date, from the
        date of deduction to the date of deposit (or ``as_of``).

    Interest is rounded to the nearest rupee.
    """
    rs = rules or rules_for(deductible_date)[0]
    cfg = rs["interest_201_1a"]
    mode = cfg["month_counting"]
    as_of = as_of or date.today()
    required = Decimal(str(tds_required))
    deducted = required if tds_deducted is None else Decimal(str(tds_deducted))
    res = InterestResult()

    short = max(ZERO, required - deducted)
    late_deducted_at = deduction_date if deduction_date and deduction_date > deductible_date else None
    if short or late_deducted_at:
        # short portion: still not deducted -> up to as_of; late deduction -> up to deduction date
        if short:
            n = months_between(deductible_date, as_of, mode)
            amt = short * Decimal(str(cfg["not_deducted_rate_per_month"])) / 100 * n
            res.not_deducted += amt
            res.explanation.append(f"Short/non deduction {short}: {cfg['not_deducted_rate_per_month']}% x {n} month(s) "
                                   f"({deductible_date:%d-%m-%Y} to {as_of:%d-%m-%Y}) = {amt.quantize(Decimal('1'))}")
        if late_deducted_at and deducted:
            n = months_between(deductible_date, late_deducted_at, mode)
            amt = deducted * Decimal(str(cfg["not_deducted_rate_per_month"])) / 100 * n
            res.not_deducted += amt
            res.explanation.append(f"Late deduction {deducted}: {cfg['not_deducted_rate_per_month']}% x {n} month(s) "
                                   f"({deductible_date:%d-%m-%Y} to {late_deducted_at:%d-%m-%Y}) = {amt.quantize(Decimal('1'))}")

    if deducted:
        ded_on = deduction_date or deductible_date
        due = payment_due_date(ded_on, rs)
        paid = deposit_date or (as_of if as_of > due else None)
        if paid and paid > due:
            n = months_between(ded_on, paid, mode)
            amt = deducted * Decimal(str(cfg["deducted_not_paid_rate_per_month"])) / 100 * n
            res.late_payment = amt
            status = "deposited" if deposit_date else "not deposited as of"
            res.explanation.append(f"Late deposit (due {due:%d-%m-%Y}, {status} {paid:%d-%m-%Y}): "
                                   f"{cfg['deducted_not_paid_rate_per_month']}% x {n} month(s) on {deducted} = "
                                   f"{amt.quantize(Decimal('1'))}")
    res.not_deducted = res.not_deducted.quantize(Decimal("1"))
    res.late_payment = res.late_payment.quantize(Decimal("1"))
    if not res.explanation:
        res.explanation.append("No interest: deducted and deposited on time")
    return res


def return_due_date(fy: str, quarter: str, rules: Optional[Dict[str, Any]] = None) -> date:
    """Due date of the quarterly TDS statement (``fy="2025-26"``, ``quarter="Q1"``)."""
    start = int(fy[:4])
    rs = rules or rules_for(date(start, 4, 1))[0]
    mm, dd = (int(x) for x in rs["return_due_dates"][quarter.upper()].split("-"))
    year = start if quarter.upper() in ("Q1", "Q2") else start + 1
    return date(year, mm, dd)


def late_fee_234e(tds_amount: Any, due_date: date, filed_date: date, rules: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    """Sec 234E: Rs 200 per day of delay, capped at the TDS amount of the statement."""
    rs = rules or rules_for(due_date)[0]
    cfg = rs["late_fee_234e"]
    days = max(0, (filed_date - due_date).days)
    raw = Decimal(cfg["per_day"]) * days
    cap = Decimal(str(tds_amount))
    fee = min(raw, cap)
    return {"days_late": days, "fee": fee, "uncapped_fee": raw, "capped": raw > cap}
