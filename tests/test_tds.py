from datetime import date
from decimal import Decimal as Dec

import pytest

from tds_calc_india import (
    LowerDeductionCertificate,
    Payment,
    compute_register,
    compute_tds,
    interest_201,
    late_fee_234e,
    months_between,
    payment_due_date,
    resolve_section,
    return_due_date,
    rules_for,
)

IND = "ABCPE1234F"  # individual (P)
CO = "AAACR5055K"  # company (C)
FIRM = "AAAFR1234Q"  # firm (F)
D0 = "2025-06-10"


def reg(*payments, **kw):
    return compute_register(list(payments), **kw).rows


# ------------------------------------------------------------------- rules
def test_rules_metadata_and_fy_warning():
    rs, w = rules_for(date(2025, 6, 1))
    assert rs["_meta"]["fy"] == "2025-26" and rs["_meta"]["last_verified"] and w == []
    _, w2 = rules_for(date(2027, 6, 1))  # beyond the bundled files
    assert w2 and "No TDS rules" in w2[0]
    for key, sec in rs["sections"].items():
        assert sec.get("source"), key


def test_resolve_section_aliases():
    rs, _ = rules_for(date(2025, 6, 1))
    assert resolve_section("194c", rs) == ("194C", [])
    assert resolve_section("194J(a)", rs)[0] == "194J_FTS"
    key, warns = resolve_section("194J", rs)
    assert key == "194J_PROF" and warns
    with pytest.raises(KeyError):
        resolve_section("194ZZ", rs)


# ------------------------------------------------------------------- 194C
@pytest.mark.parametrize("pan,rate,tds", [(IND, 1, 500), (CO, 2, 1000), (FIRM, 2, 1000)])
def test_194c_rates_by_payee(pan, rate, tds):
    r = compute_tds(50000, "194C", pan=pan, on=D0)
    assert r.rate == rate and r.tds == tds


def test_194c_single_threshold():
    assert compute_tds(30000, "194C", pan=IND, on=D0).tds == 0  # not exceeding 30,000
    assert compute_tds(30001, "194C", pan=IND, on=D0).tds == 300


def test_194c_aggregate_catch_up():
    rows = reg(*[Payment(f"2025-0{m}-05", "Ram Contractors", IND, "194C", 25000) for m in (4, 5, 6, 7)],
               Payment("2025-08-05", "Ram Contractors", IND, "194C", 10000))
    assert [r.tds for r in rows] == [0, 0, 0, 0, 1100]  # 1,10,000 crosses 1 lakh -> 1% on whole
    assert rows[-1].base == 110000 and "earlier payments" in " ".join(rows[-1].explanation)
    more = reg(*[Payment(f"2025-0{m}-05", "Ram", IND, "194C", 25000) for m in (4, 5, 6, 7, 8)],
               Payment("2025-09-05", "Ram", IND, "194C", 5000))
    assert more[-1].base == 5000 and more[-1].tds == 50  # after crossing, only new amount


def test_194c_single_then_aggregate_no_double_count():
    rows = reg(Payment("2025-04-05", "X", IND, "194C", 40000), Payment("2025-05-05", "X", IND, "194C", 20000),
               Payment("2025-06-05", "X", IND, "194C", 45000))
    assert [r.tds for r in rows] == [400, 0, 650]  # 3rd: aggregate 1,05,000; base 1,05,000 - 40,000
    assert sum(r.base for r in rows) == 105000


def test_threshold_resets_each_fy_and_is_per_party():
    rows = reg(Payment("2026-03-20", "A", IND, "194C", 90000), Payment("2025-04-02", "A", IND, "194C", 20000),
               Payment("2025-04-03", "B", "ABCPF1234G", "194C", 20000))
    by_date = {str(r.payment.date): r for r in rows}
    assert by_date["2026-03-20"].tds == 1100  # FY 2025-26 aggregate 1,10,000
    assert by_date["2025-04-03"].tds == 0  # different party


def test_party_without_pan_tracked_by_name_and_206aa():
    rows = reg(Payment(D0, "Shyam", None, "194C", 40000), Payment(D0, " shyam ", "", "194C", 70000))
    assert rows[0].rate == 20 and rows[0].tds == 8000
    assert rows[1].base == 70000  # aggregate 1,10,000 crossed, 40,000 already covered
    assert any("206AA" in e for e in rows[0].explanation)


# -------------------------------------------------------- other sections
def test_194j_threshold_and_types():
    assert compute_tds(50000, "194J_PROF", pan=IND, on=D0).tds == 0
    assert compute_tds(50001, "194J_PROF", pan=IND, on=D0).tds == 5000
    assert compute_tds(60000, "194J(a)", pan=CO, on=D0).tds == 1200
    assert compute_tds(1000, "194J_DIRECTOR", pan=IND, on=D0).tds == 100  # no threshold


def test_194i_per_month():
    rows = reg(Payment("2025-04-01", "Landlord", IND, "194I_LB", 45000),
               Payment("2025-04-20", "Landlord", IND, "194I_LB", 10000),
               Payment("2025-05-01", "Landlord", IND, "194I_LB", 45000))
    assert [r.tds for r in rows] == [0, 5500, 0]
    assert compute_tds(60000, "194I(a)", pan=CO, on=D0).tds == 1200


def test_194h_aggregate():
    rows = reg(Payment("2025-04-01", "Agent", IND, "194H", 15000), Payment("2025-05-01", "Agent", IND, "194H", 6000))
    assert [r.tds for r in rows] == [0, 420]


def test_194q_excess_only_and_no_pan_5pct():
    rows = reg(Payment("2025-04-10", "Supplier", CO, "194Q", 4000000),
               Payment("2025-05-10", "Supplier", CO, "194Q", 2000000),
               Payment("2025-06-10", "Supplier", CO, "194Q", 1000000))
    assert [r.base for r in rows] == [0, 1000000, 1000000] and [r.tds for r in rows] == [0, 1000, 1000]
    nopan = reg(Payment("2025-04-10", "S2", None, "194Q", 6000000))
    assert nopan[0].rate == 5 and nopan[0].tds == 50000


def test_194a_variants():
    assert compute_tds(50000, "194A_BANK", pan=IND, on=D0).tds == 0
    assert compute_tds(60000, "194A_BANK", pan=IND, on=D0).tds == 6000
    assert compute_tds(90000, "194A_BANK_SENIOR", pan=IND, on=D0).tds == 0
    assert compute_tds(10001, "194A_OTHERS", pan=IND, on=D0).tds == 1000


def test_inoperative_pan_and_rounding():
    r = compute_tds(33333, "194C", pan=IND, on=D0, pan_operative=False)
    assert r.rate == 20 and r.tds == 6667 and "inoperative" in " ".join(r.explanation)
    assert compute_tds(30050, "194C", pan=IND, on=D0).tds == 301  # 300.50 -> 301 (Sec 288B)


def test_ignore_threshold():
    assert compute_tds(10000, "194C", pan=IND, on=D0, ignore_threshold=True).tds == 100


def test_negative_amount_rejected():
    with pytest.raises(ValueError):
        reg(Payment(D0, "A", IND, "194C", -5))


# ------------------------------------------------------------------- LDC
def test_lower_deduction_certificate_limit_and_validity():
    cert = LowerDeductionCertificate(CO, "194J_PROF", rate="2", limit=100000, valid_from="2025-04-01",
                                     valid_to="2025-09-30", certificate_no="LDC123")
    rows = reg(Payment("2025-05-01", "Consult", CO, "194J_PROF", 80000),
               Payment("2025-06-01", "Consult", CO, "194J_PROF", 50000),
               Payment("2025-10-15", "Consult", CO, "194J_PROF", 10000), certificates=[cert])
    assert rows[0].tds == 1600 and rows[0].ldc_amount == 80000
    assert rows[1].tds == 400 + 3000  # 20,000 at 2% + 30,000 at 10%
    assert rows[2].tds == 1000  # certificate expired
    assert "LDC123" in " ".join(rows[0].explanation)


def test_ldc_not_used_without_valid_pan():
    cert = LowerDeductionCertificate(CO, "194C", 0.5, 1000000, "2025-04-01", "2026-03-31")
    rows = reg(Payment(D0, "C", CO, "194C", 50000, pan_operative=False), certificates=[cert])
    assert rows[0].rate == 20 and rows[0].ldc_amount == 0


# --------------------------------------------------------- interest, fees
def test_months_between_modes():
    assert months_between(date(2025, 4, 25), date(2025, 5, 8)) == 2
    assert months_between(date(2025, 4, 25), date(2025, 5, 8), "period") == 1
    assert months_between(date(2025, 4, 25), date(2025, 5, 25), "period") == 2
    assert months_between(date(2025, 5, 1), date(2025, 4, 1)) == 0
    with pytest.raises(ValueError):
        months_between(date(2025, 1, 1), date(2025, 2, 1), "weekly")


def test_payment_due_dates():
    assert payment_due_date(date(2025, 4, 25)) == date(2025, 5, 7)
    assert payment_due_date(date(2025, 12, 5)) == date(2026, 1, 7)
    assert payment_due_date(date(2026, 3, 31)) == date(2026, 4, 30)


def test_interest_late_payment():
    res = interest_201(10000, date(2025, 4, 25), 10000, date(2025, 4, 25), date(2025, 5, 8))
    assert res.late_payment == 300 and res.not_deducted == 0  # 1.5% x 2 months
    on_time = interest_201(10000, date(2025, 4, 25), 10000, date(2025, 4, 25), date(2025, 5, 7))
    assert on_time.total == 0 and "No interest" in on_time.explanation[0]


def test_interest_not_deducted_and_late_deduction():
    res = interest_201(10000, date(2025, 4, 10), 0, None, None, as_of=date(2025, 7, 15))
    assert res.not_deducted == 400  # 1% x 4 months (Apr-Jul)
    late = interest_201(10000, date(2025, 4, 10), 10000, date(2025, 6, 20), date(2025, 7, 5))
    assert late.not_deducted == 300 and late.late_payment == 0  # Apr-Jun at 1%; paid by 7 Jul


def test_interest_in_register():
    rows = reg(Payment("2025-04-10", "A", IND, "194C", 50000, tds_deducted=200, deduction_date="2025-04-10",
                       deposit_date="2025-06-15"), as_of="2025-07-31")
    r = rows[0]
    assert r.tds == 500 and r.shortfall == 300
    # short 300 x 1% x 4 months = 12 ; deposited late 200 x 1.5% x 3 months = 9
    assert r.interest == 21 and "Late deposit" in r.interest_explanation


def test_late_fee_234e_and_return_due():
    assert return_due_date("2025-26", "Q1") == date(2025, 7, 31)
    assert return_due_date("2025-26", "q4") == date(2026, 5, 31)
    fee = late_fee_234e(10000, date(2025, 7, 31), date(2025, 8, 20))
    assert fee == {"days_late": 20, "fee": Dec(4000), "uncapped_fee": Dec(4000), "capped": False}
    capped = late_fee_234e(1500, date(2025, 7, 31), date(2025, 9, 30))
    assert capped["fee"] == 1500 and capped["capped"]
    assert late_fee_234e(1000, date(2025, 7, 31), date(2025, 7, 30))["fee"] == 0


def test_summary():
    res = compute_register([Payment("2025-04-01", "A", IND, "194C", 50000), Payment("2025-05-01", "A", IND, "194C", 10000),
                            Payment("2025-05-01", "B", CO, "194H", 30000)])
    summ = {(s["party"], s["section"]): s for s in res.party_section_summary()}
    assert summ[("A", "194C")]["payments"] == 2 and summ[("A", "194C")]["tds"] == 500
    assert summ[("B", "194H")]["tds"] == 600 and res.total_tds == 1100
