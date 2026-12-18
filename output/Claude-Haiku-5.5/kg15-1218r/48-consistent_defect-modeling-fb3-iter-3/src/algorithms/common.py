"""Shared helpers for maze generators and pathfinding solvers."""

from __future__ import annotations

import time
from dataclasses import dataclass, field
from typing import Dict, Iterator, List, Optional, Sequence, Tuple

import numpy as np

Point = Tuple[int, int]

# Four-directional moves: up, down, left, right.
NEIGHBOR_OFFSETS: Tuple[Tuple[int, int], ...] = ((-1, 0), (1, 0), (0, -1), (0, 1))


@dataclass
class SearchResult:
    """Outcome of a single pathfinding run.

    ``path`` is ordered from the end point back to the start point.
    """

    path: List[List[int]] = field(default_factory=list)
    nodes_explored: int = 0
    search_time: float = 0.0
    path_length: int = 0
    found: bool = False
    visited_order: List[List[int]] = field(default_factory=list)
    frontier_peak: int = 0


def is_integer_like(dtype) -> bool:
    """Return True for integer or boolean numpy dtypes."""
    return bool(np.issubdtype(dtype, np.integer) or np.issubdtype(dtype, np.bool_))


def coerce_point(point, name: str = "point") -> Point:
    """Convert a [row, column] coordinate into a tuple of Python ints."""
    if point is None or isinstance(point, (str, bytes, dict)):
        raise ValueError(f"{name} must be a coordinate pair [row, column], got {point!r}")
    try:
        items = list(point)
    except TypeError as exc:
        raise ValueError(f"{name} must be a coordinate pair [row, column]") from exc
    if len(items) != 2:
        raise ValueError(
            f"{name} must contain exactly two values [row, column], got {len(items)}"
        )
    values: List[int] = []
    for value in items:
        if isinstance(value, (bool, np.bool_)) or not isinstance(value, (int, np.integer)):
            raise ValueError(f"{name} coordinates must be integers, got {value!r}")
        values.append(int(value))
    return (values[0], values[1])


def normalize_point(point, name: str, shape: Tuple[int, int]) -> Point:
    """Convert a coordinate and check that it lies inside ``shape``."""
    coord = coerce_point(point, name)
    rows, cols = shape
    if not (0 <= coord[0] < rows and 0 <= coord[1] < cols):
        raise ValueError(
            f"{name} {list(coord)} is out of bounds for maze of shape ({rows}, {cols})"
        )
    return coord


def validate_size(size, minimum: int = 1) -> Tuple[int, int]:
    """Validate a maze size given as an int or a (rows, cols) pair."""
    if isinstance(size, (bool, np.bool_)):
        raise ValueError("size must be an integer or a (rows, cols) pair")
    if isinstance(size, (int, np.integer)):
        rows = cols = int(size)
    else:
        if isinstance(size, (str, bytes, dict)) or size is None:
            raise ValueError("size must be an integer or a (rows, cols) pair")
        try:
            items = list(size)
        except TypeError as exc:
            raise ValueError("size must be an integer or a (rows, cols) pair") from exc
        if len(items) != 2:
            raise ValueError("size must contain exactly two values (rows, cols)")
        for value in items:
            if isinstance(value, (bool, np.bool_)) or not isinstance(value, (int, np.integer)):
                raise ValueError(f"size values must be integers, got {value!r}")
        rows, cols = int(items[0]), int(items[1])
    if rows < minimum or cols < minimum:
        raise ValueError(
            f"size must be at least {minimum} in each dimension, got ({rows}, {cols}); "
            "negative or zero sizes are not allowed"
        )
    return rows, cols


def validate_maze_array(maze_matrix) -> None:
    """Raise a descriptive error if ``maze_matrix`` is not a valid 0/1 maze."""
    if not isinstance(maze_matrix, np.ndarray):
        raise TypeError(
            f"maze_matrix must be a numpy.ndarray, got {type(maze_matrix).__name__}"
        )
    if maze_matrix.size == 0:
        raise ValueError("maze_matrix is empty")
    if maze_matrix.ndim != 2:
        raise ValueError(
            f"maze_matrix must be 2-dimensional, got shape {maze_matrix.shape}"
        )
    if not is_integer_like(maze_matrix.dtype):
        raise TypeError(
            f"maze_matrix has non-numeric data type {maze_matrix.dtype}; integer data required"
        )
    if not np.isin(maze_matrix, (0, 1)).all():
        raise ValueError("maze_matrix contains values other than 0 (path) and 1 (wall)")


def iter_open_neighbors(maze: np.ndarray, node: Point) -> Iterator[Point]:
    """Yield in-bounds 4-neighbours of ``node`` that are path cells (value 0)."""
    rows, cols = maze.shape
    r, c = node
    for dr, dc in NEIGHBOR_OFFSETS:
        nr, nc = r + dr, c + dc
        if 0 <= nr < rows and 0 <= nc < cols and maze[nr, nc] == 0:
            yield (nr, nc)


def reconstruct_path(parents: Dict[Point, Optional[Point]], end: Point) -> List[List[int]]:
    """Follow parent links from ``end`` back to the start (end -> start order)."""
    path: List[List[int]] = []
    node: Optional[Point] = end
    while node is not None:
        path.append([node[0], node[1]])
        node = parents.get(node)
    return path


def to_coordinate_list(points: Sequence[Point]) -> List[List[int]]:
    """Convert tuples into plain [row, column] lists."""
    return [[int(p[0]), int(p[1])] for p in points]


class BaseSolver:
    """Common behaviour for all pathfinding solvers."""

    name = "base"

    def __init__(self) -> None:
        self.visited_matrix: Optional[np.ndarray] = None

    def solve(self, maze_matrix, start_point, end_point) -> SearchResult:
        """Search for a path. Must be implemented by subclasses."""
        raise NotImplementedError

    def _prepare(self, maze_matrix, start_point, end_point) -> Tuple[np.ndarray, Point, Point]:
        """Validate inputs and return (maze, start, end)."""
        validate_maze_array(maze_matrix)
        start = normalize_point(start_point, "start_point", maze_matrix.shape)
        end = normalize_point(end_point, "end_point", maze_matrix.shape)
        if maze_matrix[start] != 0:
            raise ValueError(
                f"start_point {list(start)} is a wall (value 1); it must be a path cell (value 0)"
            )
        if maze_matrix[end] != 0:
            raise ValueError(
                f"end_point {list(end)} is a wall (value 1); it must be a path cell (value 0)"
            )
        return maze_matrix, start, end

    def _finish(
        self,
        parents: Dict[Point, Optional[Point]],
        end: Point,
        found: bool,
        explored: int,
        order: List[List[int]],
        peak: int,
        started: float,
    ) -> SearchResult:
        """Build the SearchResult once the search has terminated."""
        path = reconstruct_path(parents, end) if found else []
        return SearchResult(
            path=path,
            nodes_explored=explored,
            search_time=time.perf_counter() - started,
            path_length=len(path),
            found=found,
            visited_order=order,
            frontier_peak=peak,
        )
