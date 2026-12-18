"""Accounting service errors. All subclass ValueError so callers that treat
ValueError as "bad request" keep working; the API layer maps the specific
types to status codes."""


class AccountingError(ValueError):
    """A business-rule violation (unbalanced entry, unknown account, ...)."""


class PeriodLockedError(AccountingError):
    """A posting dated in a closed accounting period, or outside every
    defined period once the organization has adopted periods."""


class DuplicatePostingError(AccountingError):
    """This (source_type, source_id, source_event) was already posted.
    `journal` is the existing entry, so an idempotent caller (a payment
    webhook retry) can return it instead of failing."""

    def __init__(self, message: str, journal=None):
        super().__init__(message)
        self.journal = journal


class MappingMissingError(AccountingError):
    """A posting role has no account mapped to it."""
