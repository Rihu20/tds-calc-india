from datetime import date
from decimal import Decimal as Dec

import pytest

from tds_calc_india import LowerDeductionCertificate, Payment, compute_register, compute_tds, resolve_section, rules_for
from tds_calc_india.rules import _bundled

IND = "ABCPE1234F"
FIRM_PARTNER = "ABCPF1234G"
CO = "AAACR5055K"
OLD_CODES = ["194C", "194J_FTS", "194J_PROF", "194J_DIRECTOR", "194I_PM", "194I_LB", "194H", "194Q", "194T",
             "194A_BANK", "194A_BANK_SENIOR", "194A_OTHERS"]


# ------------------------------------------------------------------ 194T
def test_194t_in_2025_26():
    rs, _ = rules_for(date(2025, 6, 1))
    sec = rs["sections"]["194T"]
    assert sec["rates"] == {"all": 10} and sec["threshold"] == {"type": "aggregate", "aggregate": 20000}
    assert sec["effective_from"] == "2025-04-01"


def test_194t_threshold_and_catch_up():
    rows = compute_register([Payment("2025-06-30", "Partner A", FIRM_PARTNER, "194T", 15000),
                             Payment("2025-09-30", "Partner A", FIRM_PARTNER, "194T", 10000)]).rows
    assert [r.tds for r in rows] == [0, 2500]
    assert compute_tds(20000, "194T", pan=IND, on="2025-07-01").tds == 0
    assert compute_tds(20001, "194T", pan=IND, on="2025-07-01").tds == 2000


# ----------------------------------------------------------- 2026-27 file
def test_both_files_bundled_and_ordered():
    fys = [r["_meta"]["fy"] for r in _bundled()]
    assert fys == ["2025-26", "2026-27"]


def test_2026_file_selected_from_1_april_2026():
    old, _ = rules_for(date(2026, 3, 31))
    new, warns = rules_for(date(2026, 4, 1))
    assert old["_meta"]["fy"] == "2025-26" and new["_meta"]["fy"] == "2026-27"
    assert new["_meta"]["confidence"] == "low"
    assert warns and "LOW confidence" in warns[0]
    assert rules_for(date(2026, 3, 31))[1] == []


def test_2026_same_rates_and_thresholds_as_2025():
    old, _ = rules_for(date(2025, 6, 1))
    new, _ = rules_for(date(2026, 6, 1))
    for code in OLD_CODES:
        k_old, _ = resolve_section(code, old)
        k_new, _ = resolve_section(code, new)
        assert old["sections"][k_old]["rates"] == new["sections"][k_new]["rates"], code
        assert old["sections"][k_old]["threshold"] == new["sections"][k_new]["threshold"], code
    for key in ("interest_201_1a", "late_fee_234e", "payment_due", "return_due_dates"):
        for field, value in old[key].items():
            if field != "source" and not field.startswith("_"):
                assert new[key][field] == value, (key, field)


@pytest.mark.parametrize("code,key", [("194C", "393-CONTRACT"), ("194c", "393-CONTRACT"), ("194J(b)", "393-PROF"),
                                      ("194J_FTS", "393-FTS"), ("194H", "393-COMMISSION"), ("194Q", "393-GOODS"),
                                      ("194T", "393-PARTNER"), ("194I(a)", "393-RENT-PM"), ("393-prof", "393-PROF")])
def test_old_numbers_work_as_aliases(code, key):
    rs, _ = rules_for(date(2026, 6, 1))
    assert resolve_section(code, rs)[0] == key


@pytest.mark.parametrize("code", ["194J", "194I", "194A"])
def test_ambiguous_old_numbers_warn(code):
    rs, _ = rules_for(date(2026, 6, 1))
    key, warns = resolve_section(code, rs)
    assert warns and "sub-types" in warns[0]


def test_every_2026_section_has_new_and_old_reference():
    rs, _ = rules_for(date(2026, 6, 1))
    for key, sec in rs["sections"].items():
        assert key.startswith("393-") and sec["new_section"] and sec["old_section"] and sec["aliases"], key


def test_compute_in_2026_with_old_code():
    r = compute_tds(50000, "194C", pan=IND, on="2026-06-10")
    assert r.section_key == "393-CONTRACT" and r.tds == 500 and r.fy == "2026-27"
    assert any("LOW confidence" in w for w in r.warnings)
    assert "new Act" in r.explanation[0]


def test_register_across_the_switch():
    rows = compute_register([Payment("2026-03-10", "Ram", IND, "194C", 90000),
                             Payment("2026-04-10", "Ram", IND, "194C", 20000)]).rows
    assert rows[0].section_key == "194C" and rows[0].tds == 900 and rows[0].warnings == []  # > 30,000 single
    # new FY + new Act: aggregate restarts, 20,000 is below both thresholds
    assert rows[1].section_key == "393-CONTRACT" and rows[1].tds == 0 and rows[1].fy == "2026-27"


def test_no_pan_and_goods_rate_in_2026():
    assert compute_tds(40000, "194C", pan=None, on="2026-06-10").rate == 20
    rows = compute_register([Payment("2026-05-01", "S", None, "194Q", 6000000)]).rows
    assert rows[0].rate == 5 and rows[0].tds == 50000


def test_ldc_with_old_code_in_2026():
    cert = LowerDeductionCertificate(CO, "194J_PROF", 2, 100000, "2026-04-01", "2027-03-31")
    rows = compute_register([Payment("2026-05-01", "C", CO, "194J(b)", 80000)], [cert]).rows
    assert rows[0].tds == 1600 and rows[0].section_key == "393-PROF"


def test_beyond_2026_27_falls_back_with_warning():
    r = compute_tds(50000, "194C", pan=IND, on="2027-06-10")
    assert r.section_key == "393-CONTRACT"
    assert any("No TDS rules" in w for w in r.warnings) and any("LOW confidence" in w for w in r.warnings)
