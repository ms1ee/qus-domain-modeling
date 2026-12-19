"""Shared error types and messages for the service layer."""


class BusinessError(Exception):
    """Raised inside a transaction to roll back and report a business-rule violation."""


SYSTEM_ERROR = "A system error occurred. Please try again later."
