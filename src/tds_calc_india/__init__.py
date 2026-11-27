"""tds-calc-india: section-wise TDS with thresholds, 206AA, Sec 197 certificates, interest and late fee."""

__version__ = "0.1.0"

from .bulk import process_file, read_register, write_working
from .calc import (
    LowerDeductionCertificate,
    Payment,
    RegisterResult,
    TDSRow,
    compute_register,
    compute_tds,
    round_tds,
)
from .interest import InterestResult, interest_201, late_fee_234e, months_between, payment_due_date, return_due_date
from .rules import load_rules_file, resolve_section, resolve_section_any, rules_for

__all__ = [
    "__version__",
    "InterestResult",
    "LowerDeductionCertificate",
    "Payment",
    "RegisterResult",
    "TDSRow",
    "compute_register",
    "compute_tds",
    "interest_201",
    "late_fee_234e",
    "load_rules_file",
    "months_between",
    "payment_due_date",
    "process_file",
    "read_register",
    "resolve_section",
    "resolve_section_any",
    "return_due_date",
    "round_tds",
    "rules_for",
    "write_working",
]
