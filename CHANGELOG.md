# Changelog

All notable changes to this project are documented here. Format follows
[Keep a Changelog](https://keepachangelog.com/en/1.1.0/); versions follow
[SemVer](https://semver.org/).

## [Unreleased]

### Fixed
- New-Act codes (e.g. `393-CONTRACT`) on payments dated before 01-Apr-2026 no longer
  fail with "Unknown TDS section": they map back through the aliases to the FY 2025-26
  section (`194C` …) with the note "new-Act code used for a pre-01-Apr-2026 payment;
  calculated under <old section> of the 1961 Act". Works in single, register, LDC and
  bulk mode (`resolve_section_any`).

### Added
- Section 194T (payments to partners by a firm, 10%, ₹20,000 aggregate, from
  01-Apr-2025) in `tds_rules_2025-26.json`.
- `tds_rules_2026-27.json` for the Income-tax Act, 2025 (from 01-Apr-2026), marked
  `"confidence": "low"`: same rates/thresholds as 2025-26, placeholder `393-…` keys
  with `new_section` / `old_section`, and the 1961-Act codes as aliases.
- Low-confidence rule files add a warning to every row computed with them.
- Section `family` field: sub-type warnings for ambiguous codes (`194J`, `194I`, `194A`)
  work in both files; section-specific no-PAN rates keyed by section.

### Changed
- Payment dates from 01-Apr-2026 use the 2026-27 file automatically (previously the
  2025-26 file with a "no rules" warning).

## [0.1.0] - 2026-11-27

### Added
- FY 2025-26 rules file: 194C, 194J (FTS / professional / director), 194I (P&M / L&B),
  194H, 194Q, 194A (bank / senior / others), 206AA, 201(1A), 234E, payment due dates.
- Threshold engine: single-or-aggregate, aggregate with catch-up, per-month, excess-over.
- Sec 197 lower-deduction certificates with limit and validity.
- `compute_tds`, `compute_register`, `interest_201`, `late_fee_234e`.
- Bulk Excel/CSV mode with working workbook; `tds-calc` CLI.
- Warning when a payment date is outside the rules file's financial year.
