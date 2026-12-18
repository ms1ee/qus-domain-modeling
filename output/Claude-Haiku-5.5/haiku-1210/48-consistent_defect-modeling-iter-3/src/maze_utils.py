"""Shared helpers for maze matrices, coordinates and grid connectivity.

Conventions:
    * Maze matrix values: 0 = passable path, 1 = wall.
    * Coordinates: [row, column] (internally tuples of Python ints).
"""

from __future__ import annotations

from collections import deque
from typing import Dict, List, Optional, Tuple

import numpy as np

PATH_VALUE = 0
WALL_VALUE = 1
# Directions in (row, column) form: up, down, left, right.
DIRECTIONS: Tuple[Tuple[int, int], ...] = ((-1, 0), (1, 0), (0, -1), (0, 1))

Coordinate = Tuple[int, int]


def _as_int(value, name: str) -> int:
    if isinstance(value, (bool, np.bool_)) or not isinstance(value, (int, np.integer)):
        raise ValueError(f"{name} must be an integer, got {value!r}")
    return int(value)


def parse_coordinate(point, name: str = "coordinate") -> Coordinate:
    """Convert a [row, column] sequence into a tuple of ints or raise ValueError."""
    if point is None or isinstance(point, (str, bytes, dict)):
        raise ValueError(f"{name} must be a sequence [row, column], got {point!r}")
    try:
        items = list(point)
    except TypeError as exc:
        raise ValueError(f"{name} must be a sequence [row, column], got {point!r}") from exc
    if len(items) != 2:
        raise ValueError(f"{name} must contain exactly 2 values [row, column], got {len(items)}")
    return _as_int(items[0], f"{name} row"), _as_int(items[1], f"{name} column")


def parse_size(size) -> Tuple[int, int]:
    """Validate a maze size given as (rows, cols) or a single int (square maze)."""
    if isinstance(size, (int, np.integer)) and not isinstance(size, (bool, np.bool_)):
        rows = cols = int(size)
    else:
        if size is None or isinstance(size, (str, bytes, dict)):
            raise ValueError(f"maze size must be a pair (rows, columns), got {size!r}")
        try:
            items = list(size)
        except TypeError as exc:
            raise ValueError(f"maze size must be a pair (rows, columns), got {size!r}") from exc
        if len(items) != 2:
            raise ValueError("maze size must contain exactly 2 values (rows, columns)")
        rows = _as_int(items[0], "maze rows")
        cols = _as_int(items[1], "maze columns")
    if rows <= 0 or cols <= 0:
        raise ValueError(f"maze size must be positive, got {rows}x{cols}")
    if rows < 3 or cols < 3:
        raise ValueError(f"maze size must be at least 3x3, got {rows}x{cols}")
    return rows, cols


def parse_start_point(start_point, rows: int, cols: int) -> Coordinate:
    """Parse a start point and check it lies inside a rows x cols matrix."""
    row, col = parse_coordinate(start_point, "start point")
    if not (0 <= row < rows and 0 <= col < cols):
        raise ValueError(
            f"start point {[row, col]} is out of bounds for maze size {rows}x{cols}"
        )
    return row, col


def cell_grid_shape(rows: int, cols: int) -> Tuple[int, int]:
    """Number of logical cells that fit in a rows x cols maze matrix."""
    return (rows - 1) // 2, (cols - 1) // 2


def start_to_cell(row: int, col: int, n_rows: int, n_cols: int) -> Coordinate:
    """Map a matrix coordinate to the logical cell that contains it."""
    return min(row // 2, n_rows - 1), min(col // 2, n_cols - 1)


def cell_to_matrix(cell_row: int, cell_col: int) -> Coordinate:
    """Matrix coordinate of the logical cell (cell_row, cell_col)."""
    return 2 * cell_row + 1, 2 * cell_col + 1


def check_matrix_basic(maze_matrix) -> Optional[str]:
    """Return an error message if the matrix is not a usable integer 0/1 grid."""
    if maze_matrix is None:
        return "maze matrix is None"
    if not isinstance(maze_matrix, np.ndarray):
        return f"maze matrix must be a numpy.ndarray, got {type(maze_matrix).__name__}"
    if maze_matrix.size == 0:
        return "maze matrix is empty"
    if maze_matrix.ndim != 2:
        return f"maze matrix must be 2-dimensional, got {maze_matrix.ndim} dimensions"
    if maze_matrix.dtype.kind not in ("i", "u"):
        return f"maze matrix must have an integer data type, got {maze_matrix.dtype}"
    invalid = np.unique(maze_matrix[(maze_matrix != PATH_VALUE) & (maze_matrix != WALL_VALUE)])
    if invalid.size:
        return f"maze matrix contains values other than 0 and 1 (e.g. {invalid[:5].tolist()})"
    return None


def check_endpoint(maze_matrix: np.ndarray, point, name: str) -> Tuple[Optional[Coordinate], Optional[str]]:
    """Validate a start/end point against a matrix. Returns (coordinate, error)."""
    try:
        coord = parse_coordinate(point, name)
    except ValueError as exc:
        return None, str(exc)
    rows, cols = maze_matrix.shape
    row, col = coord
    if not (0 <= row < rows and 0 <= col < cols):
        return None, f"{name} {[row, col]} is out of bounds for maze of shape {(rows, cols)}"
    if maze_matrix[row, col] != PATH_VALUE:
        return None, f"{name} {[row, col]} is a wall (value 1)"
    return coord, None


def prepare_search(maze_matrix, start_point, end_point):
    """Validate search inputs. Returns (start, end, error)."""
    error = check_matrix_basic(maze_matrix)
    if error is not None:
        return None, None, error
    start, error = check_endpoint(maze_matrix, start_point, "start point")
    if error is not None:
        return None, None, error
    end, error = check_endpoint(maze_matrix, end_point, "end point")
    if error is not None:
        return None, None, error
    return start, end, None


def open_neighbors(maze_matrix: np.ndarray, node: Coordinate) -> List[Coordinate]:
    """Passable 4-neighbours of ``node`` in DIRECTIONS order."""
    rows, cols = maze_matrix.shape
    row, col = node
    result: List[Coordinate] = []
    for d_row, d_col in DIRECTIONS:
        n_row, n_col = row + d_row, col + d_col
        if 0 <= n_row < rows and 0 <= n_col < cols and maze_matrix[n_row, n_col] == PATH_VALUE:
            result.append((n_row, n_col))
    return result


def reconstruct_path(parent: Dict[Coordinate, Coordinate], start: Coordinate, end: Coordinate) -> List[Coordinate]:
    """Follow parent links from end back to start and return start -> end."""
    path = [end]
    current = end
    while current != start:
        current = parent[current]
        path.append(current)
    path.reverse()
    return path


def count_components(maze_matrix: np.ndarray) -> int:
    """Number of connected groups of passable cells."""
    rows, cols = maze_matrix.shape
    seen = np.zeros((rows, cols), dtype=bool)
    components = 0
    for row in range(rows):
        for col in range(cols):
            if maze_matrix[row, col] == PATH_VALUE and not seen[row, col]:
                components += 1
                seen[row, col] = True
                queue = deque([(row, col)])
                while queue:
                    node = queue.popleft()
                    for n_node in open_neighbors(maze_matrix, node):
                        if not seen[n_node]:
                            seen[n_node] = True
                            queue.append(n_node)
    return components


def is_reachable(maze_matrix: np.ndarray, start: Coordinate, end: Coordinate) -> bool:
    """True if ``end`` can be reached from ``start`` through passable cells."""
    seen = {start}
    queue = deque([start])
    while queue:
        node = queue.popleft()
        if node == end:
            return True
        for n_node in open_neighbors(maze_matrix, node):
            if n_node not in seen:
                seen.add(n_node)
                queue.append(n_node)
    return False


def open_cell_count(maze_matrix: np.ndarray) -> int:
    """Number of passable cells."""
    return int(np.count_nonzero(maze_matrix == PATH_VALUE))
