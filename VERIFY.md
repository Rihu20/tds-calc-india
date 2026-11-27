# Items to verify against official sources

All values are in `src/tds_calc_india/data/tds_rules_2025-26.json`.

| # | Item | Value used | Why unsure | Check against |
|---|------|-----------|-----------|---------------|
| 1 | **Which law applies after 31-Mar-2026** | Bundled rules only cover FY 2025-26; other dates get a warning | Income-tax Act, 2025 effective 01-Apr-2026 renumbers TDS provisions and may change rates/thresholds | Income-tax Act 2025; CBDT notifications |
| 2 | 194C rates and thresholds | 1% / 2%; ₹30,000 single, ₹1,00,000 aggregate | | Sec 194C |
| 3 | 194J threshold raised to ₹50,000 (from ₹30,000) | ₹50,000 for FTS and professional, separately | Finance Act 2025; confirm each category has a separate limit | Finance Act 2025 |
| 4 | 194I threshold changed to ₹50,000 per month or part of month | per calendar month | Finance Act 2025 replaced ₹2,40,000 per year; "part of a month" interpretation | Finance Act 2025 |
| 5 | 194H rate 2% (from 01-Oct-2024) and threshold ₹20,000 | | Finance (No. 2) Act 2024; Finance Act 2025 | |
| 6 | 194A thresholds: ₹50,000 banks, ₹1,00,000 senior citizens, ₹10,000 others | | Finance Act 2025 | |
| 7 | 194Q: 0.1% above ₹50 lakh; 5% without PAN | | Sec 194Q, 206AA | |
| 8 | 206AA: higher of section rate or 20% (5% for 194Q) | | Sec 206AA; 206AB omitted from 01-Apr-2025 | Finance Act 2025 |
| 9 | Inoperative PAN (not linked with Aadhaar) treated like no PAN | | CBDT Circular 3/2023 | |
| 10 | 201(1A): 1% per month (not deducted), 1.5% per month (deducted, not paid); **calendar-month counting** | `month_counting: calendar` | Courts and CPC differ on "month or part of a month"; `period` mode is available | Sec 201(1A); TRACES practice |
| 11 | Deposit due 7th of next month; March: 30 April | | Rule 30(2) | Income-tax Rules |
| 12 | 234E: ₹200 per day, capped at TDS amount | | Sec 234E | |
| 13 | Return due dates 31 Jul / 31 Oct / 31 Jan / 31 May | | Rule 31A | |
| 14 | Rounding of TDS to nearest rupee | | Sec 288B | |
| 14a | **194T** partners: 10%, ₹20,000 aggregate per FY, from 01-Apr-2025 | `tds_rules_2025-26.json` → `194T` | Confirm whether the threshold is per partner per FY and which payments count (capital account interest, salary, bonus, commission) | Finance (No. 2) Act 2024 |
| 15 | Aggregate catch-up: when the FY aggregate is crossed, TDS on the whole aggregate not yet subjected to TDS | | Standard reading of 194C/194J/194H | |

## FY 2026-27 rules file (Income-tax Act, 2025) — whole file is `"confidence": "low"`

`src/tds_calc_india/data/tds_rules_2026-27.json` applies to payment dates from
01-Apr-2026. **Rates and thresholds were copied unchanged from FY 2025-26.** Section
references are placeholders. I believe resident TDS is in a table under section 393(1),
but **no table entry number is confirmed**. Please verify every row below and fill in the
correct references; then remove `"confidence": "low"` from `_meta`.

| Key in file | Old (1961 Act) section / aliases | New section recorded | To verify |
|-------------|----------------------------------|----------------------|-----------|
| `393-CONTRACT` | 194C | 393(1) — table entry ? | Section/table entry; 1%/2%; ₹30,000 / ₹1,00,000 |
| `393-FTS` | 194J (FTS, film royalty, call centre) — `194J_FTS`, `194J(a)` | 393(1) — table entry ? | Entry; 2%; ₹50,000 |
| `393-PROF` | 194J (professional) — `194J_PROF`, `194J(b)`, `194J` | 393(1) — table entry ? | Entry; 10%; ₹50,000 |
| `393-DIRECTOR` | 194J(1)(ba) — `194J_DIRECTOR` | 393(1) — table entry ? | Entry; 10%; no threshold |
| `393-RENT-PM` | 194-I (plant & machinery) — `194I_PM`, `194I(a)` | 393(1) — table entry ? | Entry; 2%; ₹50,000 per month |
| `393-RENT-LB` | 194-I (land, building, furniture) — `194I_LB`, `194I(b)`, `194I` | 393(1) — table entry ? | Entry; 10%; ₹50,000 per month |
| `393-COMMISSION` | 194H | 393(1) — table entry ? | Entry; 2%; ₹20,000 |
| `393-GOODS` | 194Q | 393(1) — table entry ? | Entry; 0.1% above ₹50 lakh; no-PAN 5% |
| `393-PARTNER` | 194T | 393(1) — table entry ? | Entry; 10%; ₹20,000 |
| `393-INT-BANK` | 194A (bank, non-senior) — `194A_BANK` | 393(1) — table entry ? | Entry; 10%; ₹50,000 |
| `393-INT-BANK-SENIOR` | 194A (bank, senior citizen) — `194A_BANK_SENIOR` | 393(1) — table entry ? | Entry; 10%; ₹1,00,000 |
| `393-INT-OTHERS` | 194A (other payers) — `194A_OTHERS`, `194A` | 393(1) — table entry ? | Entry; 10%; ₹10,000 |
| `no_pan` | 206AA | **unknown** | New section; 20% / 5% (goods) |
| `lower_deduction_certificate` | 197 | **unknown** | New section and certificate procedure |
| `interest_201_1a` | 201(1A) | **unknown** | New section; 1% / 1.5% per month; month counting |
| `late_fee_234e` | 234E | **unknown** | New section; ₹200/day capped at TDS |
| `payment_due` | Rule 30(2) (1961 Rules) | **unknown** | Income-tax Rules 2026: 7th / 30 April |
| `return_due_dates` | Rule 31A (1961 Rules) | **unknown** | Income-tax Rules 2026: quarterly due dates |
| — | Section 393 itself as the TDS section for residents | 393(1) | Confirm the section number |
| — | New-Act code on a pre-01-Apr-2026 payment is calculated under the mapped 1961-Act section (e.g. `393-PROF` → `194J_PROF`) | `rules.resolve_section_any` | Mapping follows the aliases in the 2026-27 file; re-check once real section numbers are known |
| — | Key names `393-…` | invented labels | Rename keys once the real table entries are known (keep the old codes as aliases) |
