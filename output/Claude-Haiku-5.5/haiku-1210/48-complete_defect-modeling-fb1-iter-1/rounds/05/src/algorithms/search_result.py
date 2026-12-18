"""Data container for pathfinding results."""

from dataclasses import dataclass, field


@dataclass
class SearchResult:
    """Result of a single pathfinding run.

    Attributes:
        path: list of (row, col) tuples from start to end (empty if not found).
        nodes_explored: number of nodes processed by the search.
        search_time: elapsed wall-clock time in seconds.
        path_length: number of cells in the path (0 if not found).
        found: whether a path was found.
    """

    path: list = field(default_factory=list)
    nodes_explored: int = 0
    search_time: float = 0.0
    path_length: int = 0
    found: bool = False
