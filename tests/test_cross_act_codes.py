from datetime import datetime

import pytest

from tds_calc_india import (
    LowerDeductionCertificate,
    Payment,
    compute_register,
    compute_tds,
    process_file,
    resolve_section,
    resolve_section_any,
    rules_for,
)
from datetime import date

IND = "ABCPE1234F"
CO = "AAACR5055K"
NOTE = "new-Act code used for a pre-01-Apr-2026 payment; calculated under {} of the 1961 Act"

MAPPING = [
    ("393-CONTRACT", "194C"), ("393-FTS", "194J_FTS"), ("393-PROF", "194J_PROF"), ("393-DIRECTOR", "194J_DIRECTOR"),
    ("393-RENT-PM", "194I_PM"), ("393-RENT-LB", "194I_LB"), ("393-COMMISSION", "194H"), ("393-GOODS", "194Q"),
    ("393-PARTNER", "194T"), ("393-INT-BANK", "194A_BANK"), ("393-INT-BANK-SENIOR", "194A_BANK_SENIOR"),
    ("393-INT-OTHERS", "194A_OTHERS"),
]


def test_plain_resolve_still_rejects_new_codes_in_2025():
    rs, _ = rules_for(date(2025, 6, 1))
    with pytest.raises(KeyError):
        resolve_section("393-CONTRACT", rs)


@pytest.mark.parametrize("new,old", MAPPING)
def test_every_new_code_maps_back(new, old):
    rs, _ = rules_for(date(2025, 6, 1))
    key, notes = resolve_section_any(new, rs)
    assert key == old and notes == [NOTE.format(old)]


def test_case_insensitive_and_unknown():
    rs, _ = rules_for(date(2025, 6, 1))
    assert resolve_section_any("393-prof", rs)[0] == "194J_PROF"
    with pytest.raises(KeyError, match="Unknown TDS section"):
        resolve_section_any("393-NOPE", rs)


def test_old_codes_unchanged():
    rs, _ = rules_for(date(2025, 6, 1))
    assert resolve_section_any("194C", rs) == ("194C", [])


def test_compute_tds_with_new_code_on_old_date():
    r = compute_tds(50000, "393-CONTRACT", pan=IND, on="2025-06-10")
    assert r.section_key == "194C" and r.tds == 500 and r.fy == "2025-26"
    assert NOTE.format("194C") in r.warnings and NOTE.format("194C") in r.explanation
    assert not any("LOW confidence" in w for w in r.warnings)  # calculated under 2025-26 rules


def test_ignore_threshold_with_new_code():
    assert compute_tds(10000, "393-CONTRACT", pan=IND, on="2025-06-10", ignore_threshold=True).tds == 100


def test_register_aggregates_old_and_new_codes_together():
    rows = compute_register([Payment("2025-05-01", "Ram", IND, "194C", 60000 - 35000),
                             Payment("2025-06-01", "Ram", IND, "393-CONTRACT", 80000)]).rows
    assert rows[1].section_key == "194C" and rows[1].base == 105000 and rows[1].tds == 1050


def test_ldc_given_with_new_code_on_old_date():
    cert = LowerDeductionCertificate(CO, "393-PROF", 2, 100000, "2025-04-01", "2026-03-31")
    rows = compute_register([Payment("2025-05-01", "C", CO, "194J(b)", 80000)], [cert]).rows
    assert rows[0].tds == 1600


def test_new_code_on_new_date_has_no_mapping_note():
    r = compute_tds(50000, "393-CONTRACT", pan=IND, on="2026-06-10")
    assert r.section_key == "393-CONTRACT" and not any("new-Act code" in w for w in r.warnings)


def test_bulk_mode_with_new_codes_on_old_dates(tmp_path):
    from openpyxl import Workbook, load_workbook

    wb = Workbook()
    ws = wb.active
    ws.append(["Date", "Party", "PAN", "Section", "Amount"])
    ws.append([datetime(2026, 3, 10), "Consultant", CO, "393-PROF", 75000])
    ws.append([datetime(2026, 4, 10), "Consultant", CO, "393-PROF", 75000])
    src, out = tmp_path / "reg.xlsx", tmp_path / "work.xlsx"
    wb.save(src)
    res = process_file(src, out)
    assert [r.section_key for r in res.rows] == ["194J_PROF", "393-PROF"]
    assert [r.tds for r in res.rows] == [7500, 7500]
    work = load_workbook(out)
    head = [c.value for c in work["Working"][1]]
    working_col, warn_col = head.index("Working"), head.index("Warnings")
    first = [c.value for c in work["Working"][2]]
    assert NOTE.format("194J_PROF") in first[working_col] and NOTE.format("194J_PROF") in first[warn_col]
    notes = [r[0] for r in work["Notes"].iter_rows(values_only=True)]
    assert NOTE.format("194J_PROF") in notes
