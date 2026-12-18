"""Shared data structures and helper functions for maze algorithms.

Conventions used throughout the project:
    * Maze matrix: 2-D numpy.ndarray whose values are 0 (open passage)
      or 1 (wall).
    * Coordinates: [row, column] pairs.
"""

from collections import deque
from dataclasses import dataclass, field
from typing import Any, Dict, Iterator, List, Optional, Set, Tuple

import numpy as np

OPEN_VALUE = 0
WALL_VALUE = 1
DIRECTIONS: Tuple[Tuple[int, int], ...] = ((-1, 0), (1, 0), (0, -1), (0, 1))
Point = Tuple[int, int]


@dataclass
class SearchResult:
    """Outcome of a single pathfinding run.

    ``path_length`` is the number of cells on the path, including the
    start and end cells (0 when no path was found).
    """

    path: List[List[int]] = field(default_factory=list)
    nodes_explored: int = 0
    search_time: float = 0.0
    path_length: int = 0
    found: bool = False


def check_maze_matrix(maze_matrix: Any) -> Optional[str]:
    """Validate the basic format of a maze matrix.

    Returns None when the matrix is valid, otherwise a descriptive error message.
    """
    if maze_matrix is None:
        return "Maze matrix is None; a numpy.ndarray is required."
    if not isinstance(maze_matrix, np.ndarray):
        return (
            "Maze matrix must be a numpy.ndarray, "
            f"got {type(maze_matrix).__name__}."
        )
    if maze_matrix.size == 0:
        return "Maze matrix is empty."
    if maze_matrix.ndim != 2:
        return f"Maze matrix must be 2-dimensional, got {maze_matrix.ndim} dimension(s)."
    if maze_matrix.dtype.kind not in "biuf":
        return f"Maze matrix contains non-numeric data (dtype {maze_matrix.dtype})."
    invalid = ~np.isin(maze_matrix, [OPEN_VALUE, WALL_VALUE])
    if np.any(invalid):
        bad_value = maze_matrix[invalid].flat[0]
        return (
            "Maze matrix values must be only 0 (open) or 1 (wall); "
            f"found invalid value {bad_value}."
        )
    return None


def normalize_point(point: Any, name: str = "point") -> Point:
    """Convert a [row, column] pair into a tuple of Python ints.

    Raises TypeError for malformed coordinates and ValueError for None.
    """
    if point is None:
        raise ValueError(f"{name} must not be None; expected [row, column].")
    if isinstance(point, np.ndarray):
        point = point.tolist()
    if not isinstance(point, (list, tuple)) or len(point) != 2:
        raise TypeError(f"{name} must be a [row, column] pair, got {point!r}.")
    coords = []
    for value in point:
        if isinstance(value, bool) or not isinstance(value, (int, np.integer)):
            raise TypeError(f"{name} coordinates must be integers, got {point!r}.")
        coords.append(int(value))
    return (coords[0], coords[1])


def check_point_bounds(point: Point, shape: Tuple[int, int], name: str) -> None:
    """Raise ValueError if ``point`` lies outside a maze of ``shape``."""
    row, col = point
    if not (0 <= row < shape[0] and 0 <= col < shape[1]):
        raise ValueError(
            f"{name} {list(point)} is out of bounds for a maze of shape {tuple(shape)}."
        )


def prepare_search(maze_matrix: Any, start_point: Any, end_point: Any) -> Tuple[Point, Point]:
    """Validate a search request and return normalized (start, end) tuples.

    Raises ValueError or TypeError with a descriptive message on bad input.
    """
    error = check_maze_matrix(maze_matrix)
    if error is not None:
        raise ValueError(error)
    start = normalize_point(start_point, "start_point")
    end = normalize_point(end_point, "end_point")
    check_point_bounds(start, maze_matrix.shape, "start_point")
    check_point_bounds(end, maze_matrix.shape, "end_point")
    if maze_matrix[start] != OPEN_VALUE:
        raise ValueError(f"start_point {list(start)} is a wall; it must be an open cell (0).")
    if maze_matrix[end] != OPEN_VALUE:
        raise ValueError(f"end_point {list(end)} is a wall; it must be an open cell (0).")
    return start, end


def open_grid(maze_matrix: np.ndarray) -> List[List[bool]]:
    """Return a Python nested list where True marks an open cell (fast lookups)."""
    return (np.asarray(maze_matrix) == OPEN_VALUE).tolist()


def open_neighbors(grid: List[List[bool]], point: Point) -> Iterator[Point]:
    """Yield the 4-connected open neighbours of ``point``."""
    row, col = point
    rows = len(grid)
    cols = len(grid[0])
    for d_row, d_col in DIRECTIONS:
        n_row = row + d_row
        n_col = col + d_col
        if 0 <= n_row < rows and 0 <= n_col < cols and grid[n_row][n_col]:
            yield (n_row, n_col)


def reconstruct_path(parent: Dict[Point, Point], start: Point, end: Point) -> List[List[int]]:
    """Rebuild a [row, column] path from a parent map."""
    path = [end]
    current = end
    while current != start:
        current = parent[current]
        path.append(current)
    path.reverse()
    return [[row, col] for row, col in path]


def connected_component(maze_matrix: np.ndarray, start: Point) -> Set[Point]:
    """Return the set of open cells reachable from ``start``."""
    grid = open_grid(maze_matrix)
    seen: Set[Point] = {start}
    queue = deque([start])
    while queue:
        current = queue.popleft()
        for neighbor in open_neighbors(grid, current):
            if neighbor not in seen:
                seen.add(neighbor)
                queue.append(neighbor)
    return seen


def count_open_regions(maze_matrix: np.ndarray) -> int:
    """Count the number of separate connected regions of open cells."""
    remaining: Set[Point] = {
        (int(r), int(c)) for r, c in np.argwhere(np.asarray(maze_matrix) == OPEN_VALUE)
    }
    regions = 0
    while remaining:
        seed = next(iter(remaining))
        component = connected_component(maze_matrix, seed)
        remaining -= component
        regions += 1
    return regions


def is_reachable(maze_matrix: np.ndarray, start: Point, end: Point) -> bool:
    """Return True if ``end`` can be reached from ``start`` through open cells."""
    return end in connected_component(maze_matrix, start)
