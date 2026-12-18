"""Shared data structures and helpers for maze algorithms.

Matrix convention: 0 is a passage (open cell), any other value is a wall.
Coordinates are [row, column] pairs.
"""

from __future__ import annotations

import numbers
import time  # noqa: F401  (re-exported for solver modules)
from collections import deque
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Sequence, Tuple

import numpy as np

Coordinate = Tuple[int, int]
DIRECTIONS: Tuple[Tuple[int, int], ...] = ((-1, 0), (1, 0), (0, -1), (0, 1))


@dataclass
class SearchResult:
    """Result of a single pathfinding run."""

    path: List[List[int]] = field(default_factory=list)
    nodes_explored: int = 0
    search_time: float = 0.0
    path_length: int = 0
    found_solution: bool = False
    error: Optional[str] = None

    def to_dict(self) -> Dict[str, Any]:
        """Return the result in the public dictionary format."""
        return {
            "found_solution": bool(self.found_solution),
            "path": [[int(r), int(c)] for r, c in self.path],
            "explored_nodes_count": int(self.nodes_explored),
            "path_length": int(self.path_length),
            "search_time": float(self.search_time),
            "error": self.error,
        }


def normalize_point(point: Any) -> Optional[Coordinate]:
    """Convert a [row, column] value into a tuple of ints, or None if invalid."""
    if point is None or isinstance(point, (str, bytes)):
        return None
    try:
        items = list(point)
    except TypeError:
        return None
    if len(items) != 2:
        return None
    for value in items:
        if isinstance(value, bool) or not isinstance(value, numbers.Integral):
            return None
    return int(items[0]), int(items[1])


def validate_inputs(
    maze_matrix: Any, start_point: Any, end_point: Any
) -> Tuple[Optional[str], Optional[Coordinate], Optional[Coordinate]]:
    """Validate a maze and its endpoints.

    Returns:
        (error_message, start, end). error_message is None when valid.
    """
    if not isinstance(maze_matrix, np.ndarray):
        return "maze_matrix must be a numpy.ndarray", None, None
    if maze_matrix.size == 0:
        return "maze_matrix is empty", None, None
    if maze_matrix.ndim != 2:
        return (
            f"maze_matrix must be 2-dimensional, got {maze_matrix.ndim} dimensions",
            None,
            None,
        )
    if not np.issubdtype(maze_matrix.dtype, np.integer):
        return (
            f"maze_matrix must have an integer dtype, got {maze_matrix.dtype}",
            None,
            None,
        )
    start = normalize_point(start_point)
    if start is None:
        return "start_point must be a [row, column] pair of integers", None, None
    end = normalize_point(end_point)
    if end is None:
        return "end_point must be a [row, column] pair of integers", None, None
    rows, cols = maze_matrix.shape
    for name, point in (("start_point", start), ("end_point", end)):
        if not (0 <= point[0] < rows and 0 <= point[1] < cols):
            return (
                f"{name} {list(point)} is out of bounds for maze of shape {(rows, cols)}",
                None,
                None,
            )
    if maze_matrix[start] != 0:
        return f"start_point {list(start)} is a wall", None, None
    if maze_matrix[end] != 0:
        return f"end_point {list(end)} is a wall", None, None
    return None, start, end


def open_neighbors(mask: np.ndarray, node: Coordinate) -> List[Coordinate]:
    """Return in-bounds passable 4-neighbours of ``node``.

    Args:
        mask: boolean matrix where True marks a passage.
        node: [row, column] coordinate.
    """
    row, col = node
    rows, cols = mask.shape
    result: List[Coordinate] = []
    for d_row, d_col in DIRECTIONS:
        n_row, n_col = row + d_row, col + d_col
        if 0 <= n_row < rows and 0 <= n_col < cols and mask[n_row, n_col]:
            result.append((n_row, n_col))
    return result


def reconstruct_path(parent: Dict[Coordinate, Optional[Coordinate]], end: Coordinate) -> List[Coordinate]:
    """Rebuild a start→end path from a parent map."""
    path: List[Coordinate] = []
    node: Optional[Coordinate] = end
    while node is not None:
        path.append(node)
        node = parent[node]
    path.reverse()
    return path


def is_reachable(mask: np.ndarray, start: Coordinate, end: Coordinate) -> bool:
    """Return True if ``end`` can be reached from ``start`` through passages."""
    if start == end:
        return True
    seen = np.zeros(mask.shape, dtype=bool)
    seen[start] = True
    queue = deque([start])
    while queue:
        current = queue.popleft()
        for neighbor in open_neighbors(mask, current):
            if neighbor == end:
                return True
            if not seen[neighbor]:
                seen[neighbor] = True
                queue.append(neighbor)
    return False


def count_open_components(mask: np.ndarray) -> int:
    """Count connected components of passage cells."""
    seen = np.zeros(mask.shape, dtype=bool)
    components = 0
    for row, col in np.argwhere(mask):
        start = (int(row), int(col))
        if seen[start]:
            continue
        components += 1
        seen[start] = True
        queue = deque([start])
        while queue:
            current = queue.popleft()
            for neighbor in open_neighbors(mask, current):
                if not seen[neighbor]:
                    seen[neighbor] = True
                    queue.append(neighbor)
    return components


def as_point_list(points: Sequence[Coordinate]) -> List[List[int]]:
    """Convert coordinate tuples to [row, column] lists."""
    return [[int(r), int(c)] for r, c in points]
