"""Bulk mode: Excel/CSV payment register -> TDS working workbook."""

from __future__ import annotations

import csv
import re
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Tuple, Union

from .calc import D, LowerDeductionCertificate, Payment, RegisterResult, compute_register

PathLike = Union[str, Path]

COLUMNS: Dict[str, Sequence[str]] = {
    "date": ("Date", "Payment Date", "Credit Date", "Bill Date"),
    "party": ("Party", "Party Name", "Deductee", "Vendor", "Name"),
    "pan": ("PAN", "Party PAN", "Deductee PAN"),
    "section": ("Section", "TDS Section", "Nature"),
    "amount": ("Amount", "Gross Amount", "Amount Paid", "Payment Amount"),
    "payee_type": ("Payee Type", "Deductee Type"),
    "tds_deducted": ("TDS Deducted", "Deducted", "TDS Amount"),
    "deduction_date": ("Deduction Date", "TDS Date"),
    "deposit_date": ("Deposit Date", "Challan Date", "Paid Date"),
    "ref": ("Ref", "Voucher No", "Invoice No", "Bill No"),
}
LDC_COLUMNS: Dict[str, Sequence[str]] = {
    "pan": ("PAN",), "section": ("Section",), "rate": ("Rate", "LDC Rate"), "limit": ("Limit", "Amount Limit"),
    "valid_from": ("Valid From", "From"), "valid_to": ("Valid To", "To"),
    "certificate_no": ("Certificate No", "Certificate Number", "Cert No"),
}


def _norm(h: Any) -> str:
    return re.sub(r"[^a-z0-9]", "", str(h or "").lower())


def _tables(path: Path) -> Dict[str, List[List[Any]]]:
    if path.suffix.lower() == ".csv":
        with path.open(newline="", encoding="utf-8-sig") as fh:
            return {"register": [r for r in csv.reader(fh)]}
    from openpyxl import load_workbook

    wb = load_workbook(path, read_only=True, data_only=True)
    out = {ws.title: [list(r) for r in ws.iter_rows(values_only=True)] for ws in wb.worksheets}
    wb.close()
    return out


def _records(table: List[List[Any]], spec: Dict[str, Sequence[str]], required: Sequence[str],
             label: str) -> List[Tuple[int, Dict[str, Any]]]:
    while table and all(c is None or str(c).strip() == "" for c in table[0]):
        table = table[1:]
    if not table:
        return []
    idx = {_norm(h): i for i, h in enumerate(table[0])}
    cols = {}
    for f, names in spec.items():
        for n in names:
            if _norm(n) in idx:
                cols[f] = idx[_norm(n)]
                break
    missing = [f for f in required if f not in cols]
    if missing:
        raise ValueError(f"{label}: missing column(s) {missing}; looked for {[spec[m][0] for m in missing]}")
    out = []
    for n, row in enumerate(table[1:], start=2):
        if all(c is None or str(c).strip() == "" for c in row):
            continue
        out.append((n, {f: (row[i] if i < len(row) else None) for f, i in cols.items()}))
    return out


def read_register(path: PathLike, sheet: Optional[str] = None) -> Tuple[List[Payment], List[LowerDeductionCertificate]]:
    """Read payments (first sheet or ``sheet``) and optional ``LDC`` sheet of certificates."""
    tables = _tables(Path(path))
    names = list(tables)
    main = tables[sheet] if sheet else tables[names[0]]
    payments = []
    for n, r in _records(main, COLUMNS, ("date", "party", "section", "amount"), "Payment register"):
        try:
            payments.append(Payment(
                date=r["date"], party=str(r["party"] or "").strip(), pan=str(r.get("pan") or "").strip() or None,
                section=str(r["section"]).strip(), amount=D(r["amount"]),
                payee_type=(str(r["payee_type"]).strip() or None) if r.get("payee_type") else None,
                tds_deducted=r.get("tds_deducted") if r.get("tds_deducted") not in (None, "") else None,
                deduction_date=r.get("deduction_date") or None, deposit_date=r.get("deposit_date") or None,
                ref=f"row {n}" + (f" / {r['ref']}" if r.get("ref") else ""),
            ))
        except Exception as exc:  # noqa: BLE001 - report the row
            raise ValueError(f"Payment register row {n}: {exc}") from None
    certs = []
    ldc_name = next((s for s in names if s.strip().lower() in ("ldc", "certificates", "197")), None)
    if ldc_name:
        for n, r in _records(tables[ldc_name], LDC_COLUMNS, ("pan", "section", "rate", "limit", "valid_from", "valid_to"),
                             "LDC sheet"):
            certs.append(LowerDeductionCertificate(str(r["pan"]).strip().upper(), str(r["section"]), D(r["rate"]),
                                                   D(r["limit"]), r["valid_from"], r["valid_to"],
                                                   str(r.get("certificate_no") or "")))
    return payments, certs


def write_working(result: RegisterResult, path: PathLike) -> Path:
    """Workbook with sheets Working, Party-Section Summary, Section Summary, Notes."""
    from openpyxl import Workbook
    from openpyxl.styles import Font

    def money(v: Any) -> float:
        return float(v)

    wb = Workbook()
    ws = wb.active
    ws.title = "Working"
    head = ["Ref", "Date", "Party", "PAN", "Section", "FY", "Amount", "Cumulative (FY)", "TDS Base", "Rate %",
            "TDS", "LDC Amount", "TDS Deducted", "Shortfall", "Interest 201(1A)", "Working", "Interest Working",
            "Warnings"]
    ws.append(head)
    for r in result.rows:
        p = r.payment
        ws.append([p.ref, str(p.date)[:10], p.party, p.pan or "", r.section_key, r.fy, money(D(p.amount)),
                   money(r.cumulative), money(r.base), money(r.rate), money(r.tds), money(r.ldc_amount),
                   money(D(p.tds_deducted)) if p.tds_deducted is not None else None, money(r.shortfall),
                   money(r.interest), " | ".join(r.explanation), r.interest_explanation, " | ".join(r.warnings)])
    s = wb.create_sheet("Party-Section Summary")
    s.append(["Party", "PAN", "Section", "FY", "Payments", "Amount", "TDS", "Deducted", "Shortfall", "Interest"])
    for a in result.party_section_summary():
        s.append([a["party"], a["pan"], a["section"], a["fy"], a["payments"], money(a["amount"]), money(a["tds"]),
                  money(a["deducted"]), money(a["shortfall"]), money(a["interest"])])
    sec = wb.create_sheet("Section Summary")
    sec.append(["Section", "FY", "Amount", "TDS", "Interest"])
    totals: Dict[Tuple[str, str], List[Any]] = {}
    for r in result.rows:
        t = totals.setdefault((r.section_key, r.fy), [D(0), D(0), D(0)])
        t[0] += D(r.payment.amount)
        t[1] += r.tds
        t[2] += r.interest
    for (k, fy), (amt, tds, intr) in sorted(totals.items()):
        sec.append([k, fy, money(amt), money(tds), money(intr)])
    notes = wb.create_sheet("Notes")
    notes.append(["This working is computed from the bundled rules file; verify rates and thresholds "
                  "with the Income-tax Act / CBDT notifications before filing."])
    for w in sorted({w for r in result.rows for w in r.warnings}):
        notes.append([w])
    for sheet in wb.worksheets:
        for c in sheet[1]:
            c.font = Font(bold=True)
    out = Path(path)
    wb.save(out)
    return out


def process_file(path: PathLike, output: PathLike, as_of: Any = None, sheet: Optional[str] = None) -> RegisterResult:
    """Read a register, compute TDS and interest, write the working workbook."""
    payments, certs = read_register(path, sheet)
    result = compute_register(payments, certs, as_of=as_of)
    write_working(result, output)
    return result
