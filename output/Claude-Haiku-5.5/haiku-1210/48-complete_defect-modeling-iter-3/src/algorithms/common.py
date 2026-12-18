"""Shared helpers, constants and result types for generators and solvers."""

from __future__ import annotations

from collections import deque
from dataclasses import dataclass, field
from typing import Dict, Iterator, List, Optional, Set, Tuple

import numpy as np

from config import MAX_MAZE_SIZE, MIN_MAZE_SIZE, PATH_VALUE

NEIGHBOR_OFFSETS = ((-1, 0), (1, 0), (0, -1), (0, 1))
CELL_OFFSETS = ((-2, 0), (2, 0), (0, -2), (0, 2))

Point = Tuple[int, int]


@dataclass
class SolveResult:
    """Outcome of a single search run.

    Attributes:
        path: Coordinate list [[row, column], ...] from start to end (empty if not found).
        nodes_explored: Number of nodes expanded (taken from the frontier) during search.
        search_time: Wall-clock search time in seconds.
        path_length: Number of cells in the path, including start and end (0 if not found).
        found: Whether a path from start to end was found.
    """

    path: List[List[int]] = field(default_factory=list)
    nodes_explored: int = 0
    search_time: float = 0.0
    path_length: int = 0
    found: bool = False


def coerce_int(value, name: str) -> int:
    """Convert an integer-like value to int, rejecting bools and non-integers."""
    if isinstance(value, (bool, np.bool_)):
        raise ValueError(f"{name} must be an integer, got a boolean")
    if isinstance(value, (int, np.integer)):
        return int(value)
    if isinstance(value, (float, np.floating)) and float(value).is_integer():
        return int(value)
    raise ValueError(f"{name} must be an integer, got {value!r}")


def normalize_point(point, name: str = "point") -> Point:
    """Normalize a [row, column] coordinate into a tuple of ints.

    Raises:
        ValueError: If the value is not a 2-element integer sequence.
    """
    if point is None:
        raise ValueError(f"{name} must not be None; expected [row, column]")
    if isinstance(point, (str, bytes, dict)):
        raise ValueError(f"{name} must be a sequence [row, column], got {type(point).__name__}")
    try:
        values = list(point)
    except TypeError as exc:
        raise ValueError(
            f"{name} must be a sequence [row, column], got {type(point).__name__}"
        ) from exc
    if len(values) != 2:
        raise ValueError(
            f"{name} must contain exactly two coordinates [row, column], got {len(values)}"
        )
    return coerce_int(values[0], f"{name} row"), coerce_int(values[1], f"{name} column")


def normalize_size(size) -> Tuple[int, int]:
    """Normalize a maze size into (rows, columns) with odd dimensions.

    Accepts an integer (square maze) or a pair (rows, columns). Even dimensions
    are increased by one so that the cell grid (cells at even indices) is complete.

    Raises:
        ValueError: For negative, too small, too large or malformed sizes.
    """
    try:
        values = list(size) if isinstance(size, (list, tuple, np.ndarray)) else None
    except TypeError:
        values = None

    if values is None:
        rows = cols = coerce_int(size, "size")
    else:
        if len(values) != 2:
            raise ValueError("size must be an integer or a pair (rows, columns)")
        rows = coerce_int(values[0], "rows")
        cols = coerce_int(values[1], "columns")

    for label, value in (("rows", rows), ("columns", cols)):
        if value < 0:
            raise ValueError(f"maze size must be positive, got {label}={value}")
        if value < MIN_MAZE_SIZE:
            raise ValueError(f"maze {label} must be at least {MIN_MAZE_SIZE}, got {value}")
        if value > MAX_MAZE_SIZE:
            raise ValueError(f"maze {label} must not exceed {MAX_MAZE_SIZE}, got {value}")

    if rows % 2 == 0:
        rows += 1
    if cols % 2 == 0:
        cols += 1
    return rows, cols


def to_open_mask(maze_matrix) -> List[List[bool]]:
    """Return a Python nested list where True marks an open (passable) cell."""
    return (np.asarray(maze_matrix) == PATH_VALUE).tolist()


def prepare_search(maze_matrix, start_point, end_point):
    """Validate search inputs and return (mask, rows, cols, start, end).

    Raises:
        ValueError: If the maze, start or end point is invalid.
    """
    grid = np.asarray(maze_matrix)
    if grid.ndim != 2 or grid.size == 0:
        raise ValueError("maze must be a non-empty two-dimensional array")
    rows, cols = grid.shape

    start = normalize_point(start_point, "start_point")
    end = normalize_point(end_point, "end_point")

    for name, point in (("start_point", start), ("end_point", end)):
        r, c = point
        if not (0 <= r < rows and 0 <= c < cols):
            raise ValueError(
                f"{name} {[r, c]} is out of bounds for maze of shape ({rows}, {cols})"
            )
        if grid[r, c] != PATH_VALUE:
            raise ValueError(f"{name} {[r, c]} is a wall cell; it must be a path cell")

    return to_open_mask(grid), rows, cols, start, end


def open_neighbors(mask: List[List[bool]], row: int, col: int) -> Iterator[Point]:
    """Yield the 4-connected open neighbours of (row, col)."""
    rows = len(mask)
    cols = len(mask[0])
    for dr, dc in NEIGHBOR_OFFSETS:
        nr = row + dr
        nc = col + dc
        if 0 <= nr < rows and 0 <= nc < cols and mask[nr][nc]:
            yield (nr, nc)


def reachable_cells(mask: List[List[bool]], start: Point) -> Set[Point]:
    """Return the set of open cells reachable from start (empty if start is closed)."""
    sr, sc = start
    if not mask[sr][sc]:
        return set()
    seen: Set[Point] = {start}
    queue = deque([start])
    while queue:
        r, c = queue.popleft()
        for nb in open_neighbors(mask, r, c):
            if nb not in seen:
                seen.add(nb)
                queue.append(nb)
    return seen


def is_fully_connected(mask: List[List[bool]]) -> bool:
    """Return True if there is at least one open cell and all open cells are connected."""
    open_cells = [
        (r, c)
        for r, row in enumerate(mask)
        for c, is_open in enumerate(row)
        if is_open
    ]
    if not open_cells:
        return False
    reached = reachable_cells(mask, open_cells[0])
    return len(reached) == len(open_cells)


def reconstruct_path(parent: Dict[Point, Point], start: Point, end: Point) -> List[Point]:
    """Rebuild the path start -> end from a parent map."""
    path = [end]
    node = end
    while node != start:
        node = parent[node]
        path.append(node)
    path.reverse()
    return path


def to_coordinate_list(points: List[Point]) -> List[List[int]]:
    """Convert (row, col) tuples into [row, col] lists."""
    return [[int(r), int(c)] for r, c in points]


def optional_point(point) -> Optional[Point]:
    """Normalize a point if it is not None, otherwise return None."""
    return None if point is None else normalize_point(point)
