"""Core domain models for the lottery system."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class User:
    """A participant with a name and a department group."""

    name: str
    department: str


def infer_prize_level(name: str) -> int:
    """Infer a prize level from its name. Lower number means higher level.

    First Prize -> 1, Second Prize -> 2, Third Prize -> 3, others -> 4.
    """
    lowered = name.lower()
    if "first" in lowered:
        return 1
    if "second" in lowered:
        return 2
    if "third" in lowered:
        return 3
    return 4


class Prize:
    """A prize to be drawn in one lottery round."""

    def __init__(
        self,
        name: str,
        quantity: int,
        avoid_groups: list[str] | None = None,
        associated_drawer: str | None = None,
    ) -> None:
        clean_name = str(name).strip()
        if not clean_name:
            raise ValueError("Prize name cannot be empty.")
        try:
            qty = int(quantity)
        except (TypeError, ValueError) as exc:
            raise ValueError("Prize quantity must be a whole number.") from exc
        if qty < 1:
            raise ValueError("Prize quantity must be at least 1.")

        self.name: str = clean_name
        self.quantity: int = qty
        self.avoid_groups: list[str] = [
            str(g).strip() for g in (avoid_groups or []) if str(g).strip()
        ]
        drawer = str(associated_drawer).strip() if associated_drawer else ""
        self.associated_drawer: str | None = drawer or None
        self.level: int = infer_prize_level(clean_name)

    def __repr__(self) -> str:
        return (
            f"Prize(name={self.name!r}, quantity={self.quantity}, "
            f"avoid_groups={self.avoid_groups!r}, "
            f"associated_drawer={self.associated_drawer!r})"
        )
