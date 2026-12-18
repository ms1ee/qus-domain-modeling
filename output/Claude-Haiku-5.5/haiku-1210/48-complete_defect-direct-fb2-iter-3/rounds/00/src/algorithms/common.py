"""Shared helpers for grid coordinates, neighbourhoods, generation and search results.

Coordinates are ``(row, column)`` tuples internally and are exposed as
``[row, column]`` lists in every returned dictionary.
"""

from __future__ import annotations

import time
from collections import deque
from typing import Any, Dict, List, Optional, Sequence, Tuple

import numpy as np

from config import OPEN_VALUE, WALL_VALUE

Coord = Tuple[int, int]

_NEIGHBOR_STEPS = ((-1, 0), (1, 0), (0, -1), (0, 1))
_CELL_STEPS = ((-2, 0), (2, 0), (0, -2), (0, 2))


# ---------------------------------------------------------------------------
# Coordinate helpers
# ---------------------------------------------------------------------------

def parse_point(point: Any, name: str = "point") -> Coord:
    """Convert a [row, column] value into a ``(row, column)`` integer tuple.

    Raises:
        TypeError: If the value is not a list, tuple or ndarray, or its
            elements are not integers.
        ValueError: If the value does not contain exactly two coordinates.
    """
    if point is None:
        raise ValueError(f"{name} must not be None")
    if isinstance(point, np.ndarray):
        if point.ndim != 1:
            raise ValueError(f"{name} must be a one-dimensional [row, column] coordinate")
        values = point.tolist()
    elif isinstance(point, (list, tuple)):
        values = list(point)
    else:
        raise TypeError(
            f"{name} must be a list, tuple or numpy array, got {type(point).__name__}"
        )
    if len(values) != 2:
        raise ValueError(
            f"{name} must contain exactly two coordinates [row, column], got {len(values)}"
        )
    coords: List[int] = []
    for value in values:
        if isinstance(value, bool) or not isinstance(value, (int, np.integer)):
            raise TypeError(f"{name} coordinates must be integers, got {value!r}")
        coords.append(int(value))
    return (coords[0], coords[1])


def point_to_list(point: Coord) -> List[int]:
    """Return a coordinate as a ``[row, column]`` list of Python ints."""
    return [int(point[0]), int(point[1])]


def path_to_list(path: Sequence[Coord]) -> List[List[int]]:
    """Convert a sequence of coordinate tuples into a list of ``[row, column]`` lists."""
    return [point_to_list(point) for point in path]


def in_bounds(shape: Tuple[int, ...], coord: Coord) -> bool:
    """Return True if ``coord`` lies inside a 2D grid of ``shape``."""
    return 0 <= coord[0] < shape[0] and 0 <= coord[1] < shape[1]


def manhattan_distance(a: Coord, b: Coord) -> int:
    """Manhattan distance between two grid coordinates."""
    return abs(a[0] - b[0]) + abs(a[1] - b[1])


# ---------------------------------------------------------------------------
# Maze traversal helpers
# ---------------------------------------------------------------------------

def open_neighbors(matrix: np.ndarray, coord: Coord) -> List[Coord]:
    """Return the 4-connected neighbours of ``coord`` that are open cells."""
    row, col = coord
    rows, cols = matrix.shape[0], matrix.shape[1]
    result: List[Coord] = []
    for d_row, d_col in _NEIGHBOR_STEPS:
        n_row, n_col = row + d_row, col + d_col
        if 0 <= n_row < rows and 0 <= n_col < cols and matrix[n_row, n_col] == OPEN_VALUE:
            result.append((n_row, n_col))
    return result


def reachable_distances(matrix: np.ndarray, start: Coord) -> Dict[Coord, int]:
    """Breadth-first distances (in steps) from ``start`` to every reachable open cell."""
    distances: Dict[Coord, int] = {start: 0}
    queue: deque = deque([start])
    while queue:
        node = queue.popleft()
        for neighbour in open_neighbors(matrix, node):
            if neighbour not in distances:
                distances[neighbour] = distances[node] + 1
                queue.append(neighbour)
    return distances


def reconstruct_path(parent: Dict[Coord, Optional[Coord]], end: Coord) -> List[Coord]:
    """Walk parent links back from ``end`` and return the path from the start."""
    path: List[Coord] = []
    node: Optional[Coord] = end
    while node is not None:
        path.append(node)
        node = parent[node]
    path.reverse()
    return path


def build_search_result(found: bool, path: Sequence[Coord], explored: int,
                        search_time: float) -> Dict[str, Any]:
    """Assemble the standard pathfinding result dictionary."""
    path_list = path_to_list(path) if found else []
    return {
        "found_solution": bool(found),
        "path": path_list,
        "explored_nodes_count": int(explored),
        "path_length": len(path_list),
        "search_time": float(search_time),
    }


def check_search_inputs(maze_matrix: Any, start_point: Any,
                        end_point: Any) -> Tuple[np.ndarray, Coord, Coord]:
    """Validate raw search inputs for the solver implementations.

    Raises:
        ValueError: On empty/non-2D matrices, out-of-bounds or wall endpoints.
        TypeError: On malformed coordinate types.
    """
    try:
        matrix = np.asarray(maze_matrix)
    except (ValueError, TypeError) as exc:
        raise ValueError(f"maze matrix could not be converted to an array: {exc}") from exc
    if matrix.size == 0 or matrix.ndim != 2:
        raise ValueError("maze matrix must be a non-empty two-dimensional array")
    start = parse_point(start_point, "start_point")
    end = parse_point(end_point, "end_point")
    for name, point in (("start_point", start), ("end_point", end)):
        if not in_bounds(matrix.shape, point):
            raise ValueError(
                f"{name} {list(point)} is out of bounds for maze of shape {matrix.shape}"
            )
        if matrix[point[0], point[1]] == WALL_VALUE:
            raise ValueError(f"{name} {list(point)} is a wall, not an open cell")
    return matrix, start, end


# ---------------------------------------------------------------------------
# Maze generation helpers
# ---------------------------------------------------------------------------

def parse_maze_size(size: Any) -> Tuple[int, int]:
    """Normalise a maze size (int or [rows, columns]) into ``(rows, cols)``.

    Raises:
        TypeError: If the size is not an integer or a pair of integers.
        ValueError: If any dimension is not positive.
    """
    if isinstance(size, (bool, np.bool_)):
        raise TypeError("maze size must be an integer or a pair [rows, columns]")
    if isinstance(size, (int, np.integer)):
        rows = cols = int(size)
    elif isinstance(size, (list, tuple, np.ndarray)):
        values = size.tolist() if isinstance(size, np.ndarray) else list(size)
        if not isinstance(values, list) or len(values) != 2:
            raise ValueError("maze size must be an integer or a pair [rows, columns]")
        for value in values:
            if isinstance(value, bool) or not isinstance(value, (int, np.integer)):
                raise TypeError(f"maze size dimensions must be integers, got {value!r}")
        rows, cols = int(values[0]), int(values[1])
    else:
        raise TypeError(
            f"maze size must be an integer or a pair [rows, columns], got {type(size).__name__}"
        )
    if rows <= 0 or cols <= 0:
        raise ValueError(f"maze size must be positive, got {rows}x{cols}")
    return rows, cols


def resolve_start(rows: int, cols: int, start_point: Any) -> Coord:
    """Validate a requested start and snap it to the even-indexed cell grid.

    Raises:
        ValueError: If the start point is outside the maze.
    """
    start = (0, 0) if start_point is None else parse_point(start_point, "start_point")
    if not in_bounds((rows, cols), start):
        raise ValueError(
            f"start_point {list(start)} is out of bounds for maze of size {rows}x{cols}"
        )
    return (start[0] - start[0] % 2, start[1] - start[1] % 2)


def last_cell_index(length: int) -> int:
    """Largest even index strictly inside a dimension of ``length``."""
    last = length - 1
    return last - (last % 2)


def cell_neighbors(coord: Coord, rows: int, cols: int) -> List[Coord]:
    """Cells two steps away (cells are on the even-indexed lattice) inside the grid."""
    row, col = coord
    result: List[Coord] = []
    for d_row, d_col in _CELL_STEPS:
        n_row, n_col = row + d_row, col + d_col
        if 0 <= n_row < rows and 0 <= n_col < cols:
            result.append((n_row, n_col))
    return result


def carve(matrix: np.ndarray, a: Coord, b: Coord) -> None:
    """Open cell ``a``, cell ``b`` and the wall between them."""
    matrix[a[0], a[1]] = OPEN_VALUE
    matrix[b[0], b[1]] = OPEN_VALUE
    matrix[(a[0] + b[0]) // 2, (a[1] + b[1]) // 2] = OPEN_VALUE


def build_generation_result(matrix: np.ndarray, start: Coord, end: Coord,
                            elapsed: float) -> Dict[str, Any]:
    """Assemble the standard maze generation result dictionary."""
    return {
        "maze_matrix": matrix,
        "start_point": point_to_list(start),
        "end_point": point_to_list(end),
        "generation_time": float(elapsed),
    }


def start_timer() -> float:
    """Return a high-resolution timestamp."""
    return time.perf_counter()
