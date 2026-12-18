"""Lightweight data structures used across the maze project."""

from dataclasses import dataclass, field


@dataclass
class Cell:
    """A maze cell used by the Prim generator.

    ``walls`` holds four flags in the order top, right, bottom, left.
    ``True`` means the wall is present.
    """

    row: int
    column: int
    visited: bool = False
    walls: list = field(default_factory=lambda: [True, True, True, True])


@dataclass
class PathResult:
    """Container describing the outcome of a pathfinding run."""

    path: list
    nodes_explored: int
    search_time: float
    path_length: int
