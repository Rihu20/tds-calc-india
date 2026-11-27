# Good First Issues

1. **Verify the FY 2026-27 rules (Income-tax Act, 2025)** — check each row of the
   table in VERIFY.md against the Act and Finance Act 2026, fill in the real section /
   table-entry numbers in `data/tds_rules_2026-27.json`, and remove `"confidence": "low"`.

2. **More sections** — 194-O (e-commerce), 194R (perquisites), 194S (VDA),
   194N (cash withdrawal), in both rules files.

3. **Section 192 (salary) estimator** — slab-based monthly TDS under the old and new
   regimes, with slabs in a config file.

4. **Form 26Q-ready export** — write deductee rows in the layout expected by the
   RPU (Return Preparation Utility) Excel template.

5. **Opening aggregates** — let users pass payments made earlier in the FY
   (before the register starts) so thresholds are tracked correctly.
