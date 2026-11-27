"""Section-wise TDS with single / aggregate / monthly / excess thresholds, 206AA and Sec 197 certificates.

Single payment:
    >>> from tds_calc_india import compute_tds
    >>> compute_tds(50000, "194C", pan="ABCPE1234F").tds
    Decimal('500')

A payment register (thresholds tracked per party, section and FY):
    >>> from tds_calc_india import Payment, compute_register
    >>> res = compute_register([Payment("2025-05-01", "A Co", "AAACA1234A", "194C", 25000),
    ...                         Payment("2025-06-01", "A Co", "AAACA1234A", "194C", 80000)])
    >>> [str(r.tds) for r in res.rows]       # 2nd payment crosses Rs 1 lakh -> TDS on 1,05,000
    ['0', '2100']
"""

from __future__ import annotations

import re
from collections import defaultdict
from dataclasses import dataclass, field
from datetime import date, datetime
from decimal import ROUND_HALF_UP, Decimal
from typing import Any, Dict, List, Optional, Sequence, Tuple, Union

from .rules import resolve_section_any, rules_for

Number = Union[int, float, str, Decimal]
ZERO = Decimal("0")
PAN_RE = re.compile(r"^[A-Z]{3}[ABCFGHJLPT][A-Z][0-9]{4}[A-Z]$")


def D(v: Any) -> Decimal:
    if v is None or v == "":
        return ZERO
    if isinstance(v, float):
        return Decimal(repr(v))
    return Decimal(str(v).replace(",", "").strip())


def to_date(v: Any) -> date:
    if isinstance(v, datetime):
        return v.date()
    if isinstance(v, date):
        return v
    s = str(v).strip().split(" ")[0]
    for fmt in ("%Y-%m-%d", "%d-%m-%Y", "%d/%m/%Y", "%d-%b-%Y"):
        try:
            return datetime.strptime(s, fmt).date()
        except ValueError:
            continue
    raise ValueError(f"Cannot read date {v!r}")


def fy_of(d: date) -> str:
    start = d.year if d.month >= 4 else d.year - 1
    return f"{start}-{(start + 1) % 100:02d}"


def round_tds(v: Decimal) -> Decimal:
    """Sec 288B: TDS rounded off to the nearest rupee."""
    return v.quantize(Decimal("1"), rounding=ROUND_HALF_UP)


@dataclass
class LowerDeductionCertificate:
    """Sec 197 certificate: ``rate`` (%) applies up to ``limit`` between the dates."""

    pan: str
    section: str
    rate: Number
    limit: Number
    valid_from: Any
    valid_to: Any
    certificate_no: str = ""
    used: Decimal = ZERO

    def covers(self, pan: str, section_key: str, on: date, rules: Dict[str, Any]) -> bool:
        key, _ = resolve_section_any(self.section, rules)
        return (self.pan.upper() == pan.upper() and key == section_key
                and to_date(self.valid_from) <= on <= to_date(self.valid_to))

    @property
    def remaining(self) -> Decimal:
        return max(ZERO, D(self.limit) - self.used)


@dataclass
class Payment:
    """One row of a payment register."""

    date: Any
    party: str
    pan: Optional[str]
    section: str
    amount: Number
    payee_type: Optional[str] = None  # individual_huf / company / others (default from PAN)
    tds_deducted: Optional[Number] = None  # what was actually deducted (for interest)
    deduction_date: Any = None
    deposit_date: Any = None
    pan_operative: bool = True
    ref: str = ""


@dataclass
class TDSRow:
    """Working for one payment."""

    payment: Payment
    section_key: str
    section_name: str
    fy: str
    rate: Decimal
    base: Decimal  # amount on which TDS is computed now (may include earlier payments)
    tds: Decimal
    cumulative: Decimal
    ldc_amount: Decimal = ZERO
    explanation: List[str] = field(default_factory=list)
    warnings: List[str] = field(default_factory=list)
    shortfall: Decimal = ZERO
    interest: Decimal = ZERO
    interest_explanation: str = ""


@dataclass
class RegisterResult:
    rows: List[TDSRow]

    @property
    def total_tds(self) -> Decimal:
        return sum((r.tds for r in self.rows), ZERO)

    @property
    def total_interest(self) -> Decimal:
        return sum((r.interest for r in self.rows), ZERO)

    def party_section_summary(self) -> List[Dict[str, Any]]:
        """Party + section + FY totals: amount paid, TDS, shortfall, interest."""
        agg: Dict[Tuple[str, str, str, str], Dict[str, Any]] = {}
        for r in self.rows:
            key = (r.payment.party, (r.payment.pan or "").upper(), r.section_key, r.fy)
            a = agg.setdefault(key, {"party": key[0], "pan": key[1] or "(no PAN)", "section": key[2], "fy": key[3],
                                     "payments": 0, "amount": ZERO, "tds": ZERO, "deducted": ZERO,
                                     "shortfall": ZERO, "interest": ZERO})
            a["payments"] += 1
            a["amount"] += D(r.payment.amount)
            a["tds"] += r.tds
            a["deducted"] += D(r.payment.tds_deducted) if r.payment.tds_deducted is not None else ZERO
            a["shortfall"] += r.shortfall
            a["interest"] += r.interest
        return sorted(agg.values(), key=lambda a: (a["party"], a["section"], a["fy"]))


def _payee_type(p: Payment, rules: Dict[str, Any]) -> str:
    if p.payee_type:
        return p.payee_type
    pan = (p.pan or "").upper()
    return rules["payee_types"].get(pan[3:4], "others") if len(pan) == 10 else "others"


def _rate(sec: Dict[str, Any], payee: str) -> Decimal:
    rates = sec["rates"]
    if "all" in rates:
        return D(rates["all"])
    return D(rates.get(payee, rates.get("others")))


class _Tracker:
    """Running totals per (party key, section, FY)."""

    def __init__(self) -> None:
        self.cum: Dict[Tuple[str, str, str], Decimal] = defaultdict(lambda: ZERO)
        self.covered: Dict[Tuple[str, str, str], Decimal] = defaultdict(lambda: ZERO)
        self.month_cum: Dict[Tuple[str, str, str], Decimal] = defaultdict(lambda: ZERO)
        self.month_covered: Dict[Tuple[str, str, str], Decimal] = defaultdict(lambda: ZERO)


def _base(sec: Dict[str, Any], amount: Decimal, key: Tuple[str, str, str], month_key: Tuple[str, str, str],
          t: _Tracker, why: List[str]) -> Decimal:
    th = sec["threshold"]
    kind = th["type"]
    before = t.cum[key]
    after = before + amount
    t.cum[key] = after
    if kind == "none":
        why.append("No threshold for this section")
        t.covered[key] = after
        return amount
    if kind == "single_or_aggregate":
        single, agg = D(th["single"]), D(th["aggregate"])
        if after > agg:
            base = after - t.covered[key]
            t.covered[key] = after
            why.append(f"Aggregate for the FY {after} exceeds Rs {agg}: TDS on {base}"
                       + (" (includes earlier payments not yet subjected to TDS)" if base > amount else ""))
            return base
        if amount > single:
            t.covered[key] += amount
            why.append(f"Single payment {amount} exceeds Rs {single}")
            return amount
        why.append(f"Below thresholds (single Rs {single}, aggregate {after} <= Rs {agg}): no TDS yet")
        return ZERO
    if kind == "aggregate":
        agg = D(th["aggregate"])
        if after > agg:
            base = after - t.covered[key]
            t.covered[key] = after
            why.append(f"Aggregate for the FY {after} exceeds Rs {agg}: TDS on {base}"
                       + (" (includes earlier payments)" if base > amount else ""))
            return base
        why.append(f"Aggregate for the FY {after} <= Rs {agg}: no TDS yet")
        return ZERO
    if kind == "per_month":
        limit = D(th["per_month"])
        m_after = t.month_cum[month_key] + amount
        t.month_cum[month_key] = m_after
        if m_after > limit:
            base = m_after - t.month_covered[month_key]
            t.month_covered[month_key] = m_after
            why.append(f"Payments for the month {m_after} exceed Rs {limit} per month: TDS on {base}")
            return base
        why.append(f"Payments for the month {m_after} <= Rs {limit}: no TDS")
        return ZERO
    if kind == "excess_over":
        limit = D(th["excess_over"])
        base = max(ZERO, after - max(limit, before))
        if base:
            why.append(f"Purchases in the FY {after} exceed Rs {limit}: TDS on the excess {base}")
        else:
            why.append(f"Purchases in the FY {after} <= Rs {limit}: no TDS")
        return base
    raise ValueError(f"Unknown threshold type {kind!r}")


def compute_register(
    payments: Sequence[Payment],
    certificates: Sequence[LowerDeductionCertificate] = (),
    as_of: Optional[Any] = None,
    rules: Optional[Dict[str, Any]] = None,
) -> RegisterResult:
    """Compute TDS row by row (in date order) with thresholds per party/section/FY.

    If ``tds_deducted`` / ``deduction_date`` / ``deposit_date`` are given, Sec
    201(1A) interest is computed (``as_of`` is used when tax was never deducted or
    deposited; default today).
    """
    from .interest import interest_201

    tracker = _Tracker()
    rows: List[TDSRow] = []
    order = sorted(range(len(payments)), key=lambda i: to_date(payments[i].date))
    ldcs = list(certificates)
    as_of_d = to_date(as_of) if as_of else date.today()
    results: Dict[int, TDSRow] = {}
    for i in order:
        p = payments[i]
        on = to_date(p.date)
        rs, warns = rules_for(on, rules)
        key_sec, w2 = resolve_section_any(p.section, rs)
        warns = warns + w2
        sec = rs["sections"][key_sec]
        amount = D(p.amount)
        if amount < 0:
            raise ValueError(f"Negative amount for {p.party} on {on}: record reversals separately")
        pan = (p.pan or "").strip().upper()
        valid_pan = bool(PAN_RE.match(pan)) and p.pan_operative
        party_key = pan if PAN_RE.match(pan) else f"NAME:{p.party.strip().lower()}"
        fy = fy_of(on)
        label = f"{key_sec} - {sec['name']}"
        if sec.get("new_section"):
            label += f" [new Act: {sec['new_section']}; old: {sec.get('old_section', '')}]"
        why: List[str] = [label] + w2  # section notes (sub-type choice, cross-Act code mapping)
        base = _base(sec, amount, (party_key, key_sec, fy), (party_key, key_sec, f"{on:%Y-%m}"), tracker, why)

        payee = _payee_type(p, rs)
        rate = _rate(sec, payee)
        if len(sec["rates"]) > 1:
            why.append(f"Payee type {payee}: rate {rate}%")
        if not valid_pan:
            no_pan = rs["no_pan"]
            special = sec.get("no_pan_rate", no_pan["section_rates"].get(key_sec, no_pan["default_rate"]))
            higher = max(rate, D(special))
            reason = "PAN not available/invalid" if not PAN_RE.match(pan) else "PAN inoperative"
            why.append(f"{reason}: Sec 206AA rate {higher}% instead of {rate}%")
            rate = higher

        ldc_amt = ZERO
        tds = base * rate / 100
        if base and valid_pan:
            for c in ldcs:
                if c.covers(pan, key_sec, on, rs) and c.remaining > 0:
                    ldc_amt = min(base, c.remaining)
                    c.used += ldc_amt
                    tds = ldc_amt * D(c.rate) / 100 + (base - ldc_amt) * rate / 100
                    why.append(f"Sec 197 certificate {c.certificate_no or ''}: {D(c.rate)}% on {ldc_amt}"
                               + (f", {rate}% on remaining {base - ldc_amt}" if base > ldc_amt else ""))
                    break
        tds = round_tds(tds)
        if base:
            why.append(f"TDS = {tds}")
        row = TDSRow(p, key_sec, sec["name"], fy, rate, base, tds, tracker.cum[(party_key, key_sec, fy)],
                     ldc_amt, why, warns)

        if p.tds_deducted is not None or p.deposit_date:
            deducted = D(p.tds_deducted) if p.tds_deducted is not None else tds
            row.shortfall = max(ZERO, tds - deducted)
            res = interest_201(
                tds_required=tds, tds_deducted=deducted, deductible_date=on,
                deduction_date=to_date(p.deduction_date) if p.deduction_date else (on if deducted else None),
                deposit_date=to_date(p.deposit_date) if p.deposit_date else None,
                as_of=as_of_d, rules=rs,
            )
            row.interest, row.interest_explanation = res.total, "; ".join(res.explanation)
        results[i] = row
    rows = [results[i] for i in order]
    return RegisterResult(rows)


def compute_tds(
    amount: Number,
    section: str,
    pan: Optional[str] = None,
    payee_type: Optional[str] = None,
    on: Any = None,
    ignore_threshold: bool = False,
    certificate: Optional[LowerDeductionCertificate] = None,
    pan_operative: bool = True,
) -> TDSRow:
    """TDS on a single payment, treating it as the only payment to that party in the FY.

    ``ignore_threshold=True`` computes TDS even below the threshold (useful when you
    already know the aggregate has been crossed).
    """
    d = to_date(on) if on else date.today()
    rs, _ = rules_for(d)
    if ignore_threshold:
        key, _ = resolve_section_any(section, rs)
        rs = {**rs, "sections": {**rs["sections"], key: {**rs["sections"][key], "threshold": {"type": "none"}}}}
    res = compute_register([Payment(d, "party", pan, section, amount, payee_type, pan_operative=pan_operative)],
                           [certificate] if certificate else (), rules=rs)
    return res.rows[0]
