"""Configuration object for path queries."""

from __future__ import annotations

from typing import Iterable, List, Optional


class PathfindingConfig:
    """Options that control how a route is searched.

    Attributes:
        mode: One of ``shortest_distance``, ``least_transfer`` or ``comprehensive``.
        max_transfers: Maximum number of line changes allowed, or None for no limit.
        preferred_lines: Line names that are preferred. Segments on other lines
            receive a small penalty during the search.
    """

    def __init__(
        self,
        mode: str = "shortest_distance",
        max_transfers: Optional[int] = None,
        preferred_lines: Optional[Iterable[str]] = None,
    ) -> None:
        self.mode = mode
        self.max_transfers = max_transfers
        self.preferred_lines: List[str] = list(preferred_lines) if preferred_lines else []

    def __repr__(self) -> str:
        return "PathfindingConfig(mode=%r, max_transfers=%r, preferred_lines=%r)" % (
            self.mode,
            self.max_transfers,
            self.preferred_lines,
        )
