"""Shared helpers, validation utilities and result types for maze algorithms.

Coordinate convention: every coordinate is a [row, column] pair.
Maze convention: 0 = open path, 1 = wall.
"""
from __future__ import annotations

from collections import deque
from dataclasses import dataclass, field
from typing import Dict, Iterator, List, Optional, Tuple

import numpy as np

Coord = Tuple[int, int]
DIRECTIONS: Tuple[Coord, ...] = ((-1, 0), (1, 0), (0, -1), (0, 1))
ALLOWED_VALUES = {0, 1}


@dataclass
class SearchResult:
    """Outcome of a single pathfinding run."""

    path: List[List[int]] = field(default_factory=list)
    nodes_explored: int = 0
    search_time: float = 0.0
    path_length: int = 0  # number of steps (len(path) - 1)
    found: bool = False

    def to_dict(self) -> Dict[str, object]:
        return {
            "found_solution": self.found,
            "path": self.path,
            "explored_nodes_count": self.nodes_explored,
            "search_time": self.search_time,
            "path_length": self.path_length,
        }


def matrix_errors(maze_matrix) -> Tuple[Optional[np.ndarray], List[str]]:
    """Check a maze matrix. Returns (uint8 array or None, list of error messages).

    The matrix must be a non-empty 2-D array with an integer (or boolean)
    dtype whose values are only 0 (path) or 1 (wall). Floating-point,
    object, and string dtypes are rejected.
    """
    if maze_matrix is None:
        return None, ["maze matrix is None"]
    try:
        arr = np.asarray(maze_matrix)
    except (ValueError, TypeError) as exc:
        return None, [f"maze matrix cannot be converted to an array: {exc}"]
    if arr.dtype.kind not in "biu":
        return None, [
            f"maze matrix must have an integer or boolean dtype, got '{arr.dtype}'"
        ]
    if arr.size == 0:
        return None, ["maze matrix is empty"]
    if arr.ndim != 2:
        return None, [f"maze matrix must be 2-dimensional, got {arr.ndim} dimension(s)"]
    unique = np.unique(arr)
    bad = [v for v in unique.tolist() if v not in ALLOWED_VALUES]
    if bad:
        return None, [
            f"maze matrix values must be 0 (path) or 1 (wall), found invalid values {bad[:5]}"
        ]
    return arr.astype(np.uint8), []


def ensure_maze_array(maze_matrix) -> np.ndarray:
    """Return a validated uint8 maze array or raise ValueError with a clear message."""
    arr, errors = matrix_errors(maze_matrix)
    if errors or arr is None:
        raise ValueError("; ".join(errors))
    return arr


def parse_point(point, name: str, shape: Tuple[int, int]) -> Coord:
    """Validate a [row, column] point against a matrix shape and return a tuple."""
    if point is None:
        raise ValueError(f"{name} must not be None")
    if isinstance(point, np.ndarray):
        point = point.tolist()
    if not isinstance(point, (list, tuple)) or len(point) != 2:
        raise ValueError(f"{name} must be a [row, column] pair, got {point!r}")
    values = []
    for v in point:
        if isinstance(v, bool) or not isinstance(v, (int, np.integer)):
            raise ValueError(f"{name} coordinates must be integers, got {point!r}")
        values.append(int(v))
    r, c = values
    rows, cols = shape
    if not (0 <= r < rows and 0 <= c < cols):
        raise ValueError(
            f"{name} {[r, c]} is out of bounds for maze of shape ({rows}, {cols})"
        )
    return (r, c)


def neighbors(maze: np.ndarray, node: Coord) -> Iterator[Coord]:
    """Yield open (0) 4-neighbours of a node."""
    r, c = node
    rows, cols = maze.shape
    for dr, dc in DIRECTIONS:
        nr, nc = r + dr, c + dc
        if 0 <= nr < rows and 0 <= nc < cols and maze[nr, nc] == 0:
            yield (nr, nc)


def reconstruct_path(parent: Dict[Coord, Optional[Coord]], start: Coord, end: Coord) -> List[List[int]]:
    """Rebuild a [row, col] coordinate list from a parent map."""
    path: List[List[int]] = []
    node: Optional[Coord] = end
    while node is not None:
        path.append([int(node[0]), int(node[1])])
        node = parent.get(node)
    path.reverse()
    return path


def bfs_distances(maze: np.ndarray, start: Coord) -> np.ndarray:
    """Return step distances from start to every cell (-1 when unreachable)."""
    dist = np.full(maze.shape, -1, dtype=np.int64)
    dist[start] = 0
    queue = deque([start])
    while queue:
        cur = queue.popleft()
        for nb in neighbors(maze, cur):
            if dist[nb] < 0:
                dist[nb] = dist[cur] + 1
                queue.append(nb)
    return dist


def count_components(maze: np.ndarray) -> int:
    """Count connected regions formed by open (0) cells."""
    rows, cols = maze.shape
    seen = np.zeros(maze.shape, dtype=bool)
    count = 0
    for r in range(rows):
        for c in range(cols):
            if maze[r, c] == 0 and not seen[r, c]:
                count += 1
                seen[r, c] = True
                queue = deque([(r, c)])
                while queue:
                    cur = queue.popleft()
                    for nb in neighbors(maze, cur):
                        if not seen[nb]:
                            seen[nb] = True
                            queue.append(nb)
    return count
