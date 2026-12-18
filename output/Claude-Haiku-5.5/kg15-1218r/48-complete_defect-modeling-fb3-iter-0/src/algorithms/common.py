"""Shared data structures and helper functions for maze generation and search."""

from __future__ import annotations

import numbers
from collections import deque
from dataclasses import dataclass
from typing import Dict, List, Optional, Sequence, Tuple

import numpy as np

from config import (
    CELL_STEP,
    DEFAULT_START_POINT,
    NEIGHBOR_DIRECTIONS,
    OPEN_VALUE,
    WALL_VALUE,
)

Point = Tuple[int, int]


@dataclass
class GenerationResult:
    """Result produced by a maze generator."""

    maze_matrix: np.ndarray
    generation_time: float
    start_point: List[int]
    end_point: List[int]

    def to_dict(self) -> dict:
        """Return the result as a plain dictionary."""
        return {
            "maze_matrix": self.maze_matrix,
            "generation_time": self.generation_time,
            "start_point": list(self.start_point),
            "end_point": list(self.end_point),
        }


class SearchResult(dict):
    """Result of a pathfinding algorithm.

    Behaves as a dictionary with keys found_solution, path,
    explored_nodes_count, path_length, search_time, plus the aliases
    found and nodes_explored. Attribute access (result.path) is also supported.
    """

    def __init__(
        self,
        found: bool,
        path: List[List[int]],
        nodes_explored: int,
        search_time: float,
        path_length: int,
    ):
        super().__init__(
            found_solution=bool(found),
            found=bool(found),
            path=[list(p) for p in path],
            explored_nodes_count=int(nodes_explored),
            nodes_explored=int(nodes_explored),
            path_length=int(path_length),
            search_time=float(search_time),
            error=None,
        )

    def __getattr__(self, name: str):
        try:
            return self[name]
        except KeyError as exc:
            raise AttributeError(name) from exc

    def to_dict(self) -> dict:
        """Return the result as a plain dictionary."""
        return dict(self)


def parse_point(point, name: str = "point") -> Point:
    """Convert a [row, column] coordinate into a tuple of Python ints.

    Raises:
        ValueError: if the point is None or does not contain exactly two values.
        TypeError: if the point is not numeric integer data.
    """
    if point is None:
        raise ValueError(f"{name} must not be None")
    if isinstance(point, (str, bytes, dict)):
        raise TypeError(f"{name} must be a [row, column] pair of integers")
    try:
        arr = np.asarray(point)
    except Exception as exc:  # pragma: no cover - defensive
        raise TypeError(f"{name} cannot be interpreted as coordinates: {exc}") from exc
    if arr.shape != (2,):
        raise ValueError(f"{name} must be a [row, column] pair, got shape {arr.shape}")
    if arr.dtype.kind not in ("i", "u"):
        raise TypeError(f"{name} must contain integers, got dtype {arr.dtype}")
    return int(arr[0]), int(arr[1])


def to_maze_array(maze_matrix) -> np.ndarray:
    """Validate a maze matrix and return it as a 2D uint8 array of 0/1 values.

    Raises:
        ValueError: for None, empty, wrongly shaped or out-of-range matrices.
        TypeError: for non-numeric matrices.
    """
    if maze_matrix is None:
        raise ValueError("maze matrix must not be None")
    try:
        arr = np.asarray(maze_matrix)
    except Exception as exc:
        raise TypeError(f"maze matrix cannot be converted to an array: {exc}") from exc
    if arr.size == 0:
        raise ValueError("maze matrix must not be empty")
    if arr.dtype.kind not in ("b", "i", "u", "f"):
        raise TypeError(f"maze matrix must be numeric, got dtype {arr.dtype}")
    if arr.ndim != 2:
        raise ValueError(f"maze matrix must be 2-dimensional, got {arr.ndim} dimensions")
    if not np.isin(arr, (0, 1)).all():
        raise ValueError("maze matrix values must be 0 (open) or 1 (wall)")
    return arr.astype(np.uint8)


def check_in_bounds(shape: Tuple[int, int], point: Point, name: str = "point") -> None:
    """Raise ValueError if the point lies outside the maze shape."""
    rows, cols = shape
    r, c = point
    if not (0 <= r < rows and 0 <= c < cols):
        raise ValueError(
            f"{name} {[r, c]} is out of bounds for maze of shape ({rows}, {cols})"
        )


def open_neighbors(maze: np.ndarray, point: Point) -> List[Point]:
    """Return the 4-connected open neighbours of a point."""
    r, c = point
    rows, cols = maze.shape
    result = []
    for dr, dc in NEIGHBOR_DIRECTIONS:
        nr, nc = r + dr, c + dc
        if 0 <= nr < rows and 0 <= nc < cols and maze[nr, nc] == OPEN_VALUE:
            result.append((nr, nc))
    return result


def prepare_search_inputs(maze_matrix, start_point, end_point):
    """Validate maze, start and end point for a search.

    Returns:
        (maze as uint8 array, start tuple, end tuple)
    """
    maze = to_maze_array(maze_matrix)
    start = parse_point(start_point, "start_point")
    end = parse_point(end_point, "end_point")
    check_in_bounds(maze.shape, start, "start_point")
    check_in_bounds(maze.shape, end, "end_point")
    if maze[start] == WALL_VALUE:
        raise ValueError(f"start_point {list(start)} lies on a wall")
    if maze[end] == WALL_VALUE:
        raise ValueError(f"end_point {list(end)} lies on a wall")
    return maze, start, end


def reconstruct_path(parent: Dict[Point, Point], start: Point, end: Point) -> List[List[int]]:
    """Rebuild the path from start to end using a parent mapping.

    Returns an empty list when end is not reachable through the parent map.
    """
    if start == end:
        return [[start[0], start[1]]]
    if end not in parent:
        return []
    nodes = [end]
    current = end
    while current != start:
        current = parent[current]
        nodes.append(current)
    nodes.reverse()
    return [[int(r), int(c)] for r, c in nodes]


def path_length_of(path: Sequence[Sequence[int]]) -> int:
    """Number of steps in a path (number of nodes minus one)."""
    return max(len(path) - 1, 0)


def manhattan_distance(a: Point, b: Point) -> int:
    """Manhattan distance between two grid points."""
    return abs(a[0] - b[0]) + abs(a[1] - b[1])


def count_reachable(maze: np.ndarray, start: Point) -> int:
    """Count open cells reachable from start."""
    visited = np.zeros(maze.shape, dtype=bool)
    visited[start] = True
    queue = deque([start])
    count = 1
    while queue:
        node = queue.popleft()
        for nb in open_neighbors(maze, node):
            if not visited[nb]:
                visited[nb] = True
                count += 1
                queue.append(nb)
    return count


def is_connected(maze: np.ndarray, start: Point, end: Point) -> bool:
    """Return True if end is reachable from start through open cells."""
    if start == end:
        return True
    visited = np.zeros(maze.shape, dtype=bool)
    visited[start] = True
    queue = deque([start])
    while queue:
        node = queue.popleft()
        for nb in open_neighbors(maze, node):
            if not visited[nb]:
                if nb == end:
                    return True
                visited[nb] = True
                queue.append(nb)
    return False


def validate_size(size) -> Tuple[int, int]:
    """Validate a (rows, cols) maze size and return it as ints.

    Raises:
        ValueError: for None, wrong length or non-positive dimensions.
        TypeError: for non-integer dimensions.
    """
    if size is None:
        raise ValueError("size must not be None")
    if isinstance(size, (str, bytes)) or not hasattr(size, "__len__"):
        raise TypeError("size must be a (rows, cols) pair of integers")
    items = list(size)
    if len(items) != 2:
        raise ValueError("size must contain exactly two values (rows, cols)")
    for name, value in zip(("rows", "cols"), items):
        if isinstance(value, bool) or not isinstance(value, numbers.Integral):
            raise TypeError(f"maze {name} must be an integer, got {type(value).__name__}")
        if value < 1:
            raise ValueError(f"maze {name} must be positive, got {int(value)}")
    return int(items[0]), int(items[1])


def resolve_generation_start(start_point: Optional[Sequence[int]], rows: int, cols: int) -> Point:
    """Validate a generation start point and snap it onto the cell grid.

    Raises:
        ValueError: if the start point is out of bounds.
    """
    if start_point is None:
        start_point = list(DEFAULT_START_POINT)
    r, c = parse_point(start_point, "start_point")
    if not (0 <= r < rows and 0 <= c < cols):
        raise ValueError(
            f"start_point {[r, c]} is out of bounds for maze size ({rows}, {cols})"
        )
    return r - r % CELL_STEP, c - c % CELL_STEP


def generation_end_cell(rows: int, cols: int) -> Point:
    """Bottom-right cell of the generation grid, used as the default end point."""
    return ((rows - 1) // CELL_STEP * CELL_STEP, (cols - 1) // CELL_STEP * CELL_STEP)
