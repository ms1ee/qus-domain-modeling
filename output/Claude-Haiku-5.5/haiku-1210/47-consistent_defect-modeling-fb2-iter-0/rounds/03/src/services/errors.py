"""Service-layer exceptions."""


class BusinessError(Exception):
    """A business rule was violated; the message is shown to the user."""
