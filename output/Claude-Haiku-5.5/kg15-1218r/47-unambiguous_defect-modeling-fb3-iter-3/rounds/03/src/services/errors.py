"""Common service-layer exceptions."""


class BusinessRuleError(Exception):
    """Raised inside a service operation when a business rule rejects the request."""
