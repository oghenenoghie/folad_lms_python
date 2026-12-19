"""Default chart of accounts for a Nigerian school, plus the posting roles
that point at it.

Adapted from Plutus (app/domain/accounting/chart_template.py and
posting_account_mappings.py): the structure (immutable code, four-digit
number, category, headers, posting roles with type guards) is the same;
the accounts are a school's, not a company's.

REVIEW STATUS: this template has not been reviewed by a qualified
accountant. It deliberately omits VAT and withholding-tax accounts: the tax
treatment of school fees, uniforms and other sales must be confirmed by an
accountant before accounts for it are added. Treat it as a starting point.

Pure module: no ORM, no Django.
"""
import enum
from dataclasses import dataclass

from .numbering import (
    ASSET,
    EQUITY,
    EXPENSE,
    LIABILITY,
    REVENUE,
    AccountCategory,
)

REVIEW_STATUS = "pending_accountant_review"

_CA = AccountCategory.CURRENT_ASSET
_NCA = AccountCategory.NON_CURRENT_ASSET
_CL = AccountCategory.CURRENT_LIABILITY
_EQ = AccountCategory.EQUITY
_REV = AccountCategory.REVENUE
_OI = AccountCategory.OTHER_INCOME
_OPEX = AccountCategory.OPERATING_EXPENSE


class TemplateKind(str, enum.Enum):
    SYSTEM = "system"  # seeded always; posting roles and core flows rely on it
    HEADER = "header"  # non-posting group in the chart tree; seeded always
    OPTIONAL = "optional"  # seeded only when the school asks for it


@dataclass(frozen=True)
class TemplateAccount:
    code: str
    number: str
    name: str
    type: str
    category: AccountCategory
    kind: TemplateKind
    parent_code: str | None = None
    note: str = ""

    @property
    def is_posting(self) -> bool:
        return self.kind != TemplateKind.HEADER


def _sys(code, number, name, type_, category, parent=None, note=""):
    return TemplateAccount(code, number, name, type_, category, TemplateKind.SYSTEM, parent, note)


def _hdr(code, number, name, type_, category, parent=None, note=""):
    return TemplateAccount(code, number, name, type_, category, TemplateKind.HEADER, parent, note)


def _opt(code, number, name, type_, category, parent=None, note=""):
    return TemplateAccount(code, number, name, type_, category, TemplateKind.OPTIONAL, parent, note)


CHART_TEMPLATE: tuple[TemplateAccount, ...] = (
    # --- Assets -----------------------------------------------------------
    _hdr("hdr_cash_bank", "1000", "Cash and Bank", ASSET, _CA),
    _sys("cash_on_hand", "1010", "Cash on Hand", ASSET, _CA, "hdr_cash_bank"),
    _sys("bank_main", "1020", "Bank - Main Account", ASSET, _CA, "hdr_cash_bank"),
    _sys(
        "payment_gateway_clearing", "1050", "Payment Gateway Clearing", ASSET, _CA, "hdr_cash_bank",
        "Card and transfer payments collected by a gateway, until it settles to the bank.",
    ),
    _sys("fees_receivable", "1200", "Student Fees Receivable", ASSET, _CA),
    _opt("staff_loans_receivable", "1210", "Staff Loans Receivable", ASSET, _CA),
    _opt("inventory_supplies", "1400", "Inventory - Uniforms, Books and Supplies", ASSET, _CA),
    _sys("fixed_assets", "1500", "Fixed Assets", ASSET, _NCA),
    _sys(
        "accumulated_depreciation", "1590", "Accumulated Depreciation", ASSET, _NCA,
        note="Contra-asset.",
    ),
    # --- Liabilities ------------------------------------------------------
    _sys("accounts_payable", "2000", "Accounts Payable", LIABILITY, _CL),
    _sys(
        "student_credits", "2100", "Student Credits (Fees Paid in Advance)", LIABILITY, _CL,
        note="Money received before it is billed. A liability until applied to an invoice.",
    ),
    _opt("caution_deposits", "2110", "Refundable Caution Deposits", LIABILITY, _CL),
    _hdr("hdr_payroll_liabilities", "2200", "Payroll Liabilities", LIABILITY, _CL),
    _opt("net_pay_payable", "2210", "Net Pay Payable", LIABILITY, _CL, "hdr_payroll_liabilities"),
    _opt("paye_payable", "2220", "PAYE Payable", LIABILITY, _CL, "hdr_payroll_liabilities"),
    _opt("pension_payable", "2230", "Pension Payable", LIABILITY, _CL, "hdr_payroll_liabilities"),
    # --- Equity -----------------------------------------------------------
    _sys("owners_equity", "3000", "Proprietor's Capital", EQUITY, _EQ),
    _sys("retained_earnings", "3100", "Retained Earnings", EQUITY, _EQ),
    _sys("opening_balance_equity", "3900", "Opening Balance Equity", EQUITY, _EQ),
    # --- Revenue ----------------------------------------------------------
    _sys("tuition_revenue", "4000", "Tuition Fees", REVENUE, _REV),
    _opt("registration_revenue", "4010", "Registration and Admission Fees", REVENUE, _REV),
    _opt("exam_fees_revenue", "4020", "Examination Fees", REVENUE, _REV),
    _opt("boarding_revenue", "4030", "Boarding and Hostel Fees", REVENUE, _REV),
    _opt("transport_revenue", "4040", "Transport Fees", REVENUE, _REV),
    _opt("uniform_books_revenue", "4050", "Sales of Uniforms and Books", REVENUE, _REV),
    _opt("levies_revenue", "4060", "Levies and Other School Charges", REVENUE, _REV),
    _sys(
        "discounts_scholarships", "4090", "Discounts and Scholarships", REVENUE, _REV,
        note="Contra-revenue: normally carries a debit balance.",
    ),
    _sys("other_income", "4800", "Other Income", REVENUE, _OI),
    _opt("donations_grants", "4810", "Donations and Grants", REVENUE, _OI),
    # --- Expenses ---------------------------------------------------------
    _opt("salaries_expense", "6010", "Salaries and Wages", EXPENSE, _OPEX),
    _opt("employer_pension_expense", "6020", "Employer Pension Contribution", EXPENSE, _OPEX),
    _opt("utilities_expense", "6100", "Utilities", EXPENSE, _OPEX),
    _opt("repairs_expense", "6200", "Repairs and Maintenance", EXPENSE, _OPEX),
    _opt("teaching_materials_expense", "6300", "Teaching Materials", EXPENSE, _OPEX),
    _sys("gateway_charges", "6500", "Bank and Payment Gateway Charges", EXPENSE, _OPEX),
    _sys("depreciation_expense", "6800", "Depreciation", EXPENSE, _OPEX),
    _sys("bad_debt_expense", "6900", "Bad Debts Written Off", EXPENSE, _OPEX),
    _opt("other_operating_expense", "7900", "Other Operating Expenses", EXPENSE, _OPEX),
)

TEMPLATE_BY_CODE: dict[str, TemplateAccount] = {a.code: a for a in CHART_TEMPLATE}

# --- Posting roles ---------------------------------------------------------
# A role is a stable name for "where this kind of money goes". Services post
# to a role's mapped account instead of a hard-coded code, so a school can
# repoint it. The type guard stops, say, FEES_RECEIVABLE being mapped to an
# expense account.

ROLE_ACCOUNT_TYPES: dict[str, frozenset[str]] = {
    "CASH_ON_HAND": frozenset({ASSET}),
    "BANK_DEFAULT": frozenset({ASSET}),
    "PAYMENT_GATEWAY_CLEARING": frozenset({ASSET}),
    "FEES_RECEIVABLE": frozenset({ASSET}),
    "STUDENT_CREDITS": frozenset({LIABILITY}),
    "ACCOUNTS_PAYABLE": frozenset({LIABILITY}),
    "TUITION_REVENUE": frozenset({REVENUE}),
    "DISCOUNTS_SCHOLARSHIPS": frozenset({REVENUE, EXPENSE}),
    "BAD_DEBT_EXPENSE": frozenset({EXPENSE}),
    "GATEWAY_CHARGES": frozenset({EXPENSE}),
    "FIXED_ASSETS": frozenset({ASSET}),
    "ACCUMULATED_DEPRECIATION": frozenset({ASSET}),
    "DEPRECIATION_EXPENSE": frozenset({EXPENSE}),
    "RETAINED_EARNINGS": frozenset({EQUITY}),
    "OPENING_BALANCE_EQUITY": frozenset({EQUITY}),
}

DEFAULT_ROLE_CODES: dict[str, str] = {
    "CASH_ON_HAND": "cash_on_hand",
    "BANK_DEFAULT": "bank_main",
    "PAYMENT_GATEWAY_CLEARING": "payment_gateway_clearing",
    "FEES_RECEIVABLE": "fees_receivable",
    "STUDENT_CREDITS": "student_credits",
    "ACCOUNTS_PAYABLE": "accounts_payable",
    "TUITION_REVENUE": "tuition_revenue",
    "DISCOUNTS_SCHOLARSHIPS": "discounts_scholarships",
    "BAD_DEBT_EXPENSE": "bad_debt_expense",
    "GATEWAY_CHARGES": "gateway_charges",
    "FIXED_ASSETS": "fixed_assets",
    "ACCUMULATED_DEPRECIATION": "accumulated_depreciation",
    "DEPRECIATION_EXPENSE": "depreciation_expense",
    "RETAINED_EARNINGS": "retained_earnings",
    "OPENING_BALANCE_EQUITY": "opening_balance_equity",
}

# Every default role must point at an account the template seeds by default.
if any(TEMPLATE_BY_CODE[code].kind == TemplateKind.OPTIONAL for code in DEFAULT_ROLE_CODES.values()):
    raise RuntimeError("a default posting role points at an optional account")
if set(DEFAULT_ROLE_CODES) != set(ROLE_ACCOUNT_TYPES):
    raise RuntimeError("DEFAULT_ROLE_CODES and ROLE_ACCOUNT_TYPES must name the same roles")
