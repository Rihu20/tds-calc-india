from datetime import datetime

import pytest

from tds_calc_india import process_file, read_register
from tds_calc_india.cli import main


@pytest.fixture
def register(tmp_path):
    from openpyxl import Workbook

    wb = Workbook()
    ws = wb.active
    ws.title = "Payments"
    ws.append(["Date", "Party Name", "PAN", "Section", "Amount", "TDS Deducted", "Deduction Date", "Deposit Date",
               "Voucher No"])
    ws.append([datetime(2025, 4, 5), "Ram Contractors", "ABCPE1234F", "194C", 25000, 0, None, None, "V1"])
    ws.append([datetime(2025, 5, 5), "Ram Contractors", "ABCPE1234F", "194C", 80000, 1050, datetime(2025, 5, 5),
               datetime(2025, 6, 10), "V2"])
    ws.append([datetime(2025, 5, 9), "Consultant LLP", "AAAFR1234Q", "194J_PROF", 75000, None, None, None, "V3"])
    ws.append([datetime(2025, 6, 1), "No PAN Vendor", None, "194C", 40000, None, None, None, "V4"])
    ldc = wb.create_sheet("LDC")
    ldc.append(["PAN", "Section", "Rate", "Limit", "Valid From", "Valid To", "Certificate No"])
    ldc.append(["AAAFR1234Q", "194J_PROF", 1, 500000, datetime(2025, 4, 1), datetime(2026, 3, 31), "CERT9"])
    p = tmp_path / "register.xlsx"
    wb.save(p)
    return p


def test_read_register(register):
    payments, certs = read_register(register)
    assert len(payments) == 4 and payments[0].ref == "row 2 / V1"
    assert certs[0].certificate_no == "CERT9"


def test_process_file(register, tmp_path):
    from openpyxl import load_workbook

    out = tmp_path / "working.xlsx"
    res = process_file(register, out, as_of="2025-07-31")
    tds = [r.tds for r in res.rows]
    assert tds == [0, 1050, 750, 8000]  # 194C catch-up 1,05,000 @1%; LDC 1%; no PAN 20%
    wb = load_workbook(out)
    assert wb.sheetnames == ["Working", "Party-Section Summary", "Section Summary", "Notes"]
    assert wb["Working"].max_row == 5 and wb["Working"]["K3"].value == 1050
    # deposited 10-Jun after due 7-Jun -> 1.5% x 2 months on 1050 = 31.5 -> 32
    assert wb["Working"]["O3"].value == 32
    assert wb["Party-Section Summary"].max_row == 4


def test_csv_and_missing_columns(tmp_path):
    p = tmp_path / "r.csv"
    p.write_text("Date,Party,PAN,Section,Amount\n10-06-2025,A,ABCPE1234F,194H,25000\n", encoding="utf-8")
    payments, _ = read_register(p)
    assert payments[0].amount == 25000
    bad = tmp_path / "bad.csv"
    bad.write_text("Date,Party\n10-06-2025,A\n", encoding="utf-8")
    with pytest.raises(ValueError, match="missing column"):
        read_register(bad)
    junk = tmp_path / "junk.csv"
    junk.write_text("Date,Party,Section,Amount\n10-06-2025,A,194C,abc\n", encoding="utf-8")
    with pytest.raises(ValueError, match="row 2"):
        read_register(junk)


def test_cli(register, tmp_path, capsys):
    assert main(["single", "50000", "--section", "194C", "--pan", "ABCPE1234F", "--date", "2025-06-01"]) == 0
    assert "TDS: Rs 500" in capsys.readouterr().out
    out = tmp_path / "w.xlsx"
    assert main(["bulk", str(register), "--out", str(out), "--as-of", "2025-07-31"]) == 0
    assert out.exists()
    assert main(["interest", "--tds", "10000", "--deductible", "2025-04-25", "--deduction-date", "2025-04-25",
                 "--deposit-date", "2025-05-08"]) == 0
    assert "Rs 300" in capsys.readouterr().out
    assert main(["late-fee", "--tds", "10000", "--due", "2025-07-31", "--filed", "2025-08-20"]) == 0
    assert "Rs 4000" in capsys.readouterr().out
    assert main(["single", "100", "--section", "194ZZ"]) == 2
