"""Account numbers and categories for the chart of accounts.

Ported from Plutus (app/domain/accounting/numbering.py). An account's
`code` is an immutable slug that every ledger line is posted against;
accountants work with the account *number* ("1000 Cash on Hand"), which
sits in a range by category. The category says where the account is
reported: which section of the balance sheet or of the income statement.

Ranges (four digits, non-overlapping):

    1000-1499  current assets          2000-2499  current liabilities
    1500-1999  non-current assets      2500-2999  non-current liabilities
    3000-3999  equity (funds and reserves)
    4000-4799  revenue                 4800-4999  other income
    5000-5999  direct costs            6000-7999  overheads (operating expenses)

Pure module: no ORM, no Django.
"""
import enum

ASSET = "asset"
LIABILITY = "liability"
EQUITY = "equity"
REVENUE = "revenue"
EXPENSE = "expense"

ACCOUNT_TYPES = (ASSET, LIABILITY, EQUITY, REVENUE, EXPENSE)


class AccountCategory(str, enum.Enum):
    CURRENT_ASSET = "current_asset"
    NON_CURRENT_ASSET = "non_current_asset"
    CURRENT_LIABILITY = "current_liability"
    NON_CURRENT_LIABILITY = "non_current_liability"
    EQUITY = "equity"
    REVENUE = "revenue"
    OTHER_INCOME = "other_income"
    DIRECT_COST = "direct_cost"
    OPERATING_EXPENSE = "operating_expense"


CATEGORY_TYPE: dict[AccountCategory, str] = {
    AccountCategory.CURRENT_ASSET: ASSET,
    AccountCategory.NON_CURRENT_ASSET: ASSET,
    AccountCategory.CURRENT_LIABILITY: LIABILITY,
    AccountCategory.NON_CURRENT_LIABILITY: LIABILITY,
    AccountCategory.EQUITY: EQUITY,
    AccountCategory.REVENUE: REVENUE,
    AccountCategory.OTHER_INCOME: REVENUE,
    AccountCategory.DIRECT_COST: EXPENSE,
    AccountCategory.OPERATING_EXPENSE: EXPENSE,
}

CATEGORY_RANGES: dict[AccountCategory, tuple[int, int]] = {
    AccountCategory.CURRENT_ASSET: (1000, 1499),
    AccountCategory.NON_CURRENT_ASSET: (1500, 1999),
    AccountCategory.CURRENT_LIABILITY: (2000, 2499),
    AccountCategory.NON_CURRENT_LIABILITY: (2500, 2999),
    AccountCategory.EQUITY: (3000, 3999),
    AccountCategory.REVENUE: (4000, 4799),
    AccountCategory.OTHER_INCOME: (4800, 4999),
    AccountCategory.DIRECT_COST: (5000, 5999),
    AccountCategory.OPERATING_EXPENSE: (6000, 7999),
}

CATEGORY_LABELS: dict[AccountCategory, str] = {
    AccountCategory.CURRENT_ASSET: "Current assets",
    AccountCategory.NON_CURRENT_ASSET: "Non-current assets",
    AccountCategory.CURRENT_LIABILITY: "Current liabilities",
    AccountCategory.NON_CURRENT_LIABILITY: "Non-current liabilities",
    AccountCategory.EQUITY: "Funds and reserves",
    AccountCategory.REVENUE: "Revenue",
    AccountCategory.OTHER_INCOME: "Other income",
    AccountCategory.DIRECT_COST: "Direct costs",
    AccountCategory.OPERATING_EXPENSE: "Overheads",
}

# Step used when auto-assigning the next free number in a category.
NUMBER_STEP = 10


def category_for_number(number: str) -> AccountCategory | None:
    """The category whose range contains `number`, or None if it is not a
    four-digit number inside any range."""
    if not (len(number) == 4 and number.isdigit()):
        return None
    value = int(number)
    for category, (low, high) in CATEGORY_RANGES.items():
        if low <= value <= high:
            return category
    return None


def validate_number_for_category(number: str, category: AccountCategory) -> None:
    """Raises ValueError unless `number` is four digits and inside the
    category's range."""
    if not (len(number) == 4 and number.isdigit()):
        raise ValueError("an account number must be exactly four digits")
    low, high = CATEGORY_RANGES[category]
    if not low <= int(number) <= high:
        raise ValueError(
            f"account number {number} is outside the {CATEGORY_LABELS[category]} "
            f"range {low}-{high}"
        )


def next_free_number(category: AccountCategory, taken: set[str]) -> str:
    """The lowest unused number in the category's range, stepping by
    NUMBER_STEP from the bottom of the range. Falls back to any free number
    in the range if every step is used."""
    low, high = CATEGORY_RANGES[category]
    for candidate in range(low, high + 1, NUMBER_STEP):
        if str(candidate) not in taken:
            return str(candidate)
    for candidate in range(low, high + 1):
        if str(candidate) not in taken:
            return str(candidate)
    raise ValueError(f"no free account numbers left in the {CATEGORY_LABELS[category]} range")
