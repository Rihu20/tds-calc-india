"""Load the TDS rule set (rates, thresholds, interest, fees) for a date."""

from __future__ import annotations

import json
from datetime import date
from functools import lru_cache
from importlib import resources
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple, Union

PathLike = Union[str, Path]


@lru_cache(maxsize=None)
def _bundled() -> List[Dict[str, Any]]:
    folder = resources.files("tds_calc_india").joinpath("data")
    out = []
    for entry in folder.iterdir():
        if entry.name.startswith("tds_rules_") and entry.name.endswith(".json"):
            out.append(json.loads(entry.read_text(encoding="utf-8")))
    return sorted(out, key=lambda r: r["_meta"]["valid_from"])


def load_rules_file(path: PathLike) -> Dict[str, Any]:
    """Load a custom rules JSON (same layout as the bundled file)."""
    return json.loads(Path(path).read_text(encoding="utf-8"))


def rules_for(on: Optional[date] = None, custom: Optional[Dict[str, Any]] = None) -> Tuple[Dict[str, Any], List[str]]:
    """Return ``(rules, warnings)`` for a payment date.

    If no rule set covers the date, the nearest one is used and a warning says so.
    """
    sets = [custom] if custom else _bundled()
    if on is None:
        return sets[-1], _confidence_warnings(sets[-1])
    for r in sets:
        if date.fromisoformat(r["_meta"]["valid_from"]) <= on <= date.fromisoformat(r["_meta"]["valid_to"]):
            return r, _confidence_warnings(r)
    nearest = min(sets, key=lambda r: min(abs((on - date.fromisoformat(r["_meta"]["valid_from"])).days),
                                          abs((on - date.fromisoformat(r["_meta"]["valid_to"])).days)))
    return nearest, [f"No TDS rules for {on:%d-%m-%Y}; used FY {nearest['_meta']['fy']} rules "
                     f"({nearest['_meta']['act']}). Add a rules file for this year."] + _confidence_warnings(nearest)


def _confidence_warnings(rules: Dict[str, Any]) -> List[str]:
    meta = rules["_meta"]
    if str(meta.get("confidence", "")).lower() == "low":
        return [f"FY {meta['fy']} rules ({meta['act']}) are LOW confidence: section numbers, rates and "
                "thresholds must be verified (see VERIFY.md)"]
    return []


def family_of(key: str, section: Dict[str, Any]) -> str:
    """Old-style section family, e.g. ``194J`` for ``194J_PROF`` or ``393-PROF``."""
    return str(section.get("family", key.split("_")[0])).upper()


def resolve_section_any(code: str, rules: Dict[str, Any]) -> Tuple[str, List[str]]:
    """Like :func:`resolve_section`, but also accepts codes from the *other* bundled rule files.

    A new-Act code such as ``393-CONTRACT`` used for a payment dated before
    01-Apr-2026 is mapped back through its aliases to the matching FY 2025-26 section
    (``194C``), with the note "new-Act code used for a pre-01-Apr-2026 payment;
    calculated under 194C of the 1961 Act".

    Raises:
        KeyError: if no bundled rule file knows the code.
    """
    try:
        return resolve_section(code, rules)
    except KeyError as exc:
        original_error = exc
    target_keys = {k.upper(): k for k in rules["sections"]}
    target_from = date.fromisoformat(rules["_meta"]["valid_from"])
    for other in _bundled():
        if other is rules or other["_meta"]["fy"] == rules["_meta"]["fy"]:
            continue
        try:
            src_key, _ = resolve_section(code, other)
        except KeyError:
            continue
        src = other["sections"][src_key]
        # exact section keys only, so the mapping is never ambiguous ("194J_PROF", not "194J")
        for candidate in [src_key] + list(src.get("aliases", [])):
            key = target_keys.get(candidate.upper().replace(" ", ""))
            if key is None:
                continue
            other_from = date.fromisoformat(other["_meta"]["valid_from"])
            if other_from > target_from and "1961" in rules["_meta"]["act"]:
                note = (f"new-Act code used for a pre-{other_from:%d-%b-%Y} payment; "
                        f"calculated under {key} of the 1961 Act")
            else:
                note = (f"code {code!r} from the FY {other['_meta']['fy']} rules mapped to {key} "
                        f"for FY {rules['_meta']['fy']}")
            return key, [note]
    raise original_error


def resolve_section(code: str, rules: Dict[str, Any]) -> Tuple[str, List[str]]:
    """Map user input (``194J(b)``, ``194c``, ``194I``, ``393-PROF``) to a section key of
    ``rules``. Old 1961-Act numbers work in the 2026-27 file through ``aliases``.
    Returns (key, warnings).

    Raises:
        KeyError: unknown section.
    """
    text = str(code).strip().upper().replace(" ", "")
    sections = rules["sections"]
    upper_keys = {k.upper(): k for k in sections}
    if text in upper_keys:
        return upper_keys[text], []
    for key, sec in sections.items():
        aliases = [a.upper().replace(" ", "") for a in sec.get("aliases", [])]
        if text in aliases:
            warns = []
            siblings = [k for k, s in sections.items() if family_of(k, s) == text]
            if len(siblings) > 1:
                warns.append(f"Section '{code}' has sub-types {siblings}; treated as {key} ({sec['name']}). "
                             "Use the exact sub-type to be sure.")
            return key, warns
    raise KeyError(f"Unknown TDS section {code!r}. Known: {', '.join(sections)}")
