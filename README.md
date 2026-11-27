# tds-calc-india

> Section-wise **TDS** done right: 194C, 194J, 194I, 194H, 194Q, 194A with **single and aggregate thresholds** (including the catch-up when the aggregate is crossed), **206AA** no-PAN rate, **Sec 197 lower-deduction certificates**, **201(1A) interest**, **234E late fee**, and a **bulk mode** that turns your Excel payment register into a party- and section-wise working.

[![CI](https://github.com/Rihu20/tds-calc-india/actions/workflows/ci.yml/badge.svg)](https://github.com/Rihu20/tds-calc-india/actions)
![Python](https://img.shields.io/badge/python-3.9%2B-blue) ![License: MIT](https://img.shields.io/badge/license-MIT-green)

> ⚠️ **Law change.** Two rule files are bundled and chosen by payment date:
> **FY 2025-26** (Income-tax Act, 1961 as amended by Finance Act 2025) and
> **FY 2026-27** (Income-tax Act, 2025, from 1 April 2026). The 2026-27 file is
> marked **low confidence**: it copies the 2025-26 rates and thresholds and uses
> placeholder new section references (`393-CONTRACT`, `393-PROF`, …). Every row in
> that year carries a warning until the file is verified. Old numbers (`194C`,
> `194J(b)`, `194T` …) still work as aliases. Dates outside both files fall back to
> the nearest file, also with a warning.

## Install

```bash
pip install tds-calc-india
```

## Usage

### 1. One payment

```python
from tds_calc_india import compute_tds

r = compute_tds(50000, "194C", pan="ABCPE1234F", on="2025-06-10")
r.tds, r.rate          # (Decimal('500'), Decimal('1'))   individual/HUF contractor 1%
r.explanation          # ['194C - Payments to contractors', 'Single payment 50000 exceeds Rs 30000', ...]
```

### 2. Aggregate threshold with catch-up

```python
from tds_calc_india import Payment, compute_register

res = compute_register([
    Payment("2025-04-05", "Ram Contractors", "ABCPE1234F", "194C", 25000),
    Payment("2025-05-05", "Ram Contractors", "ABCPE1234F", "194C", 25000),
    Payment("2025-06-05", "Ram Contractors", "ABCPE1234F", "194C", 60000),   # FY total 1,10,000
])
[str(r.tds) for r in res.rows]     # ['0', '0', '1100']  -> 1% on the whole 1,10,000
```

### 3. No PAN (206AA) and lower-deduction certificate (197)

```python
from tds_calc_india import LowerDeductionCertificate

compute_tds(40000, "194C", pan=None, on="2025-06-10").tds         # Decimal('8000')  (20%)
cert = LowerDeductionCertificate("AAACR5055K", "194J_PROF", rate=2, limit=100000,
                                 valid_from="2025-04-01", valid_to="2026-03-31", certificate_no="LDC123")
compute_register([Payment("2025-05-01", "Consult", "AAACR5055K", "194J_PROF", 80000)], [cert]).rows[0].tds
# Decimal('1600')
```

### 4. Interest u/s 201(1A) and late fee u/s 234E

```python
from datetime import date
from tds_calc_india import interest_201, late_fee_234e

interest_201(10000, deductible_date=date(2025, 4, 25), tds_deducted=10000,
             deduction_date=date(2025, 4, 25), deposit_date=date(2025, 5, 8)).total   # 300 (1.5% x 2 months)
late_fee_234e(10000, due_date=date(2025, 7, 31), filed_date=date(2025, 8, 20))["fee"]  # 4000
```

### 5. Bulk mode: Excel payment register → working

Register columns (any order, common header names accepted): `Date, Party, PAN,
Section, Amount` and optionally `Payee Type, TDS Deducted, Deduction Date,
Deposit Date, Voucher No`. An optional sheet named **`LDC`** lists certificates
(`PAN, Section, Rate, Limit, Valid From, Valid To, Certificate No`).

```python
from tds_calc_india import process_file
res = process_file("payments_fy25-26.xlsx", "tds_working.xlsx", as_of="2026-03-31")
res.party_section_summary()
```

The output has sheets **Working** (row-by-row base, rate, TDS, shortfall, interest
and a plain-English working), **Party-Section Summary**, **Section Summary** and
**Notes** (rule version and warnings).

### 6. Command line

```bash
tds-calc single 75000 --section 194J_PROF --pan AAACR5055K --date 2025-06-01
tds-calc bulk payments.xlsx --out working.xlsx --as-of 2026-03-31
tds-calc interest --tds 10000 --deductible 2025-04-25 --deduction-date 2025-04-25 --deposit-date 2025-05-08
tds-calc late-fee --tds 10000 --due 2025-07-31 --filed 2025-08-20
```

## Sections and codes

| Code | Meaning | Rate | Threshold (FY 2025-26) |
|------|---------|------|------------------------|
| `194C` | Contractors | 1% ind/HUF, 2% others | ₹30,000 single or ₹1,00,000 aggregate |
| `194J_FTS` (`194J(a)`) | Technical services, call centre, film royalty | 2% | ₹50,000 |
| `194J_PROF` (`194J(b)`, `194J`) | Professional fees, royalty | 10% | ₹50,000 |
| `194J_DIRECTOR` | Director fees | 10% | none |
| `194I_PM` / `194I_LB` | Rent: plant & machinery / land, building, furniture | 2% / 10% | ₹50,000 per month |
| `194H` | Commission, brokerage | 2% | ₹20,000 |
| `194Q` | Purchase of goods | 0.1% | on amount above ₹50 lakh |
| `194T` | Salary, remuneration, interest, bonus or commission to partners by a firm (from 01-Apr-2025) | 10% | ₹20,000 |
| `194A_BANK` / `_SENIOR` / `194A_OTHERS` | Interest | 10% | ₹50,000 / ₹1,00,000 / ₹10,000 |

All of this lives in `src/tds_calc_india/data/tds_rules_2025-26.json` and
`tds_rules_2026-27.json` (keys `393-…`, with the 1961-Act codes above as aliases),
with sources and `last_verified`. Check [VERIFY.md](VERIFY.md).

```python
compute_tds(50000, "194C", pan="ABCPE1234F", on="2026-06-10").section_key   # '393-CONTRACT'
```

## हिंदी सारांश

`tds-calc-india` सेक्शन-वार TDS की गणना करता है — 194C, 194J, 194I, 194H, 194Q, 194A —
सिंगल और सालाना (aggregate) सीमा के साथ (सीमा पार होते ही पिछली रकम पर भी TDS), बिना PAN
पर 206AA की ऊँची दर, धारा 197 का कम कटौती प्रमाणपत्र, देर से कटौती/जमा पर 201(1A) ब्याज
और 234E लेट फ़ीस। Excel पेमेंट रजिस्टर से पार्टी- और सेक्शन-वार पूरी वर्किंग भी बनाता है।
ध्यान दें: FY 2025-26 के नियम पुराने अधिनियम (1961) के हैं; 1 अप्रैल 2026 से नया आयकर
अधिनियम 2025 लागू है, जिसकी फ़ाइल अभी "low confidence" है और जाँच बाकी है।

## Contributing

The most needed contribution is **verifying `data/tds_rules_2026-27.json`** against
the Income-tax Act, 2025 (new section and table-entry numbers, any rate/threshold
changes by Finance Act 2026) and then removing `"confidence": "low"`.
See [CONTRIBUTING.md](CONTRIBUTING.md) and [GOOD_FIRST_ISSUES.md](GOOD_FIRST_ISSUES.md).

## License

MIT © Himanshu Dhyani
