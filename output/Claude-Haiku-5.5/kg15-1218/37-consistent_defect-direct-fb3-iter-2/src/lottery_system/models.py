"""Core data models and text helpers."""

from dataclasses import dataclass, field


def clean_text(text) -> str:
    """Trim text and collapse internal whitespace."""
    return " ".join(str(text).split())


def normalize(text) -> str:
    """Normalized form used for case-insensitive comparisons."""
    return clean_text(text if text is not None else "").casefold()


@dataclass
class User:
    name: str
    department: str


@dataclass
class Prize:
    name: str
    quantity: int
    avoid_groups: list[str] = field(default_factory=list)
    associated_drawer: str | None = None
