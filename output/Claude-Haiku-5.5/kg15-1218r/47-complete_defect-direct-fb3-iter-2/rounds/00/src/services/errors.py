"""Shared service-layer exceptions."""


class BusinessRuleError(Exception):
    """Raised inside a transaction when a business rule rejects an operation.

    The message is shown to the user; the transaction is rolled back.
    """
