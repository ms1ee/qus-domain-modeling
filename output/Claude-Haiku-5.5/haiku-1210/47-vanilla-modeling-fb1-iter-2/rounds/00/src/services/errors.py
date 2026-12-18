"""Shared service-layer exceptions."""


class BusinessError(Exception):
    """A business-rule violation. The message is safe to show to the user."""
