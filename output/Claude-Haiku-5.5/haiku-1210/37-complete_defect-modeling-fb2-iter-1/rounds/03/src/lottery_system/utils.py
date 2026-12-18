"""Small shared helpers."""


def norm(text: str) -> str:
    """Normalize text for case-insensitive, whitespace-tolerant comparison."""
    return " ".join(str(text).split()).casefold()
