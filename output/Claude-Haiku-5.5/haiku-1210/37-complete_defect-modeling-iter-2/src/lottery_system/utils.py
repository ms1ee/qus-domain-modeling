"""Shared helper functions."""


def normalize(text: str) -> str:
    """Normalize a name or group label for case-insensitive comparison."""
    return " ".join((text or "").split()).casefold()
