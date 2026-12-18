"""Shared grid helpers for maze generation, solving and validation.

Conventions used throughout the project:
- Maze matrix: 2-D numpy array. 0 = open path, 1 = wall.
- Coordinates: [row, column] pairs of Python ints.
- Generated mazes place cells at odd (row, column) indices; the cell
  between two neighbouring cells sits at the odd/even position in between.
"""

from __future__ import annotations

from collections import deque
from typing import Any, Dict, Iterator, List, Sequence, Tuple

import numpy as np

PATH_VALUE = 0
WALL_VALUE = 1
MIN_MAZE_DIMENSION = 3
DIRECTIONS: Tuple[Tuple[int, int], ...] = ((-1, 0), (1, 0), (0, -1), (0, 1))


def _is_integer(value: Any) -> bool:
    """Return True for Python or numpy integers (booleans excluded)."""
    return isinstance(value, (int, np.integer)) and not isinstance(value, (bool, np.bool_))


def parse_point(point: Any, name: str = "point") -> List[int]:
    """Parse a [row, column] coordinate into a list of Python ints."""
    if point is None:
        raise ValueError(f"{name} must not be None")
    if isinstance(point, (str, bytes, dict)):
        raise TypeError(f"{name} must be a sequence [row, column]")
    try:
        items = list(point)
    except TypeError as exc:
        raise TypeError(f"{name} must be a sequence [row, column]") from exc
    if len(items) != 2:
        raise ValueError(f"{name} must contain exactly two values [row, column], got {len(items)}")
    for value in items:
        if not _is_integer(value):
            raise TypeError(f"{name} coordinates must be integers, got {value!r}")
    return [int(items[0]), int(items[1])]


def check_point_in_bounds(point: Sequence[int], shape: Sequence[int], name: str = "point") -> None:
    """Raise ValueError if the point lies outside a maze of the given shape."""
    rows, cols = int(shape[0]), int(shape[1])
    row, col = int(point[0]), int(point[1])
    if not (0 <= row < rows and 0 <= col < cols):
        raise ValueError(f"{name} {[row, col]} is out of bounds for a {rows}x{cols} maze")


def to_maze_array(maze_matrix: Any) -> np.ndarray:
    """Convert input to a non-empty, 2-D, numeric numpy array."""
    if maze_matrix is None:
        raise ValueError("maze matrix must not be None")
    if isinstance(maze_matrix, (str, bytes)):
        raise TypeError("maze matrix must be a numeric 2-D array, got a string")
    try:
        arr = np.asarray(maze_matrix)
    except (ValueError, TypeError) as exc:
        raise TypeError(f"maze matrix could not be converted to a numeric array: {exc}") from exc
    if arr.size == 0:
        raise ValueError("maze matrix is empty")
    if not (np.issubdtype(arr.dtype, np.number) or arr.dtype == np.bool_):
        raise TypeError(f"maze matrix must contain numeric values, got dtype {arr.dtype}")
    if arr.ndim != 2:
        raise ValueError(f"maze matrix must be 2-D, got a {arr.ndim}-D array")
    return arr


def find_non_binary_values(arr: np.ndarray) -> List[Any]:
    """Return the list of values in the array that are neither 0 nor 1."""
    invalid = []
    for value in np.unique(arr).tolist():
        if value not in (0, 1):
            invalid.append(value)
    return invalid


def validate_binary_matrix(arr: np.ndarray) -> None:
    """Raise ValueError if the matrix contains values other than 0 and 1."""
    invalid = find_non_binary_values(arr)
    if invalid:
        raise ValueError(
            "maze matrix must contain only 0 (path) and 1 (wall); "
            f"found invalid values {invalid[:5]}"
        )


def normalize_size(size: Any) -> Tuple[int, int]:
    """Normalize an int or (rows, cols) pair into a validated tuple."""
    if isinstance(size, (bool, np.bool_)):
        raise TypeError("size must be an int or a (rows, cols) pair, not a boolean")
    if _is_integer(size):
        rows = cols = int(size)
    else:
        try:
            items = list(size)
        except TypeError as exc:
            raise TypeError("size must be an int or a (rows, cols) pair") from exc
        if len(items) != 2:
            raise ValueError("size must contain exactly two dimensions (rows, cols)")
        for value in items:
            if not _is_integer(value):
                raise TypeError(f"size dimensions must be integers, got {value!r}")
        rows, cols = int(items[0]), int(items[1])
    if rows <= 0 or cols <= 0:
        raise ValueError(f"maze size must be positive, got {rows}x{cols}")
    if rows < MIN_MAZE_DIMENSION or cols < MIN_MAZE_DIMENSION:
        raise ValueError(
            f"maze size must be at least {MIN_MAZE_DIMENSION}x{MIN_MAZE_DIMENSION}, got {rows}x{cols}"
        )
    return rows, cols


def snap_to_cell(point: Sequence[int], shape: Sequence[int]) -> List[int]:
    """Snap a valid in-bounds point to the nearest lattice cell (odd coordinates)."""
    snapped = []
    for value in point[:2]:
        value = int(value)
        if value % 2 == 1:
            snapped.append(value)
        else:
            snapped.append(value - 1 if value >= 2 else 1)
    return snapped


def _last_odd(length: int) -> int:
    """Largest odd index strictly below length."""
    return length - 1 if length % 2 == 0 else length - 2


def default_end_point(shape: Sequence[int]) -> List[int]:
    """Bottom-right lattice cell of a maze with the given shape."""
    return [_last_odd(int(shape[0])), _last_odd(int(shape[1]))]


def iter_neighbors(row: int, col: int, shape: Sequence[int]) -> Iterator[Tuple[int, int]]:
    """Yield in-bounds 4-neighbours of (row, col)."""
    rows, cols = int(shape[0]), int(shape[1])
    for dr, dc in DIRECTIONS:
        nr, nc = row + dr, col + dc
        if 0 <= nr < rows and 0 <= nc < cols:
            yield nr, nc


def reconstruct_path(parent: Dict[Tuple[int, int], Any], start: Tuple[int, int],
                     end: Tuple[int, int]) -> List[List[int]]:
    """Rebuild the path by walking parent links from end back to start."""
    path: List[List[int]] = []
    current = (int(end[0]), int(end[1]))
    start = (int(start[0]), int(start[1]))
    while True:
        path.append([current[0], current[1]])
        if current == start:
            break
        if current not in parent or parent[current] is None:
            raise RuntimeError("broken parent chain while reconstructing path")
        current = parent[current]
    return path


def reachable_mask(arr: np.ndarray, start: Sequence[int]) -> np.ndarray:
    """Boolean mask of all open cells reachable from start (4-connectivity)."""
    mask = np.zeros(arr.shape, dtype=bool)
    sr, sc = int(start[0]), int(start[1])
    if arr[sr, sc] != PATH_VALUE:
        return mask
    mask[sr, sc] = True
    queue = deque([(sr, sc)])
    while queue:
        r, c = queue.popleft()
        for nr, nc in iter_neighbors(r, c, arr.shape):
            if not mask[nr, nc] and arr[nr, nc] == PATH_VALUE:
                mask[nr, nc] = True
                queue.append((nr, nc))
    return mask


def count_components(arr: np.ndarray) -> int:
    """Count connected components of open cells."""
    remaining = arr == PATH_VALUE
    count = 0
    while True:
        positions = np.argwhere(remaining)
        if positions.size == 0:
            break
        r, c = int(positions[0][0]), int(positions[0][1])
        component = reachable_mask(arr, (r, c))
        remaining = remaining & ~component
        count += 1
    return count


def make_search_result(found: bool, path: List[List[int]], explored: int, elapsed: float,
                       visit_status: np.ndarray, visited_order: List[List[int]]) -> Dict[str, Any]:
    """Build the uniform dictionary returned by every solver."""
    return {
        "found_solution": bool(found),
        "path": path,
        "explored_nodes_count": int(explored),
        "path_length": len(path),
        "search_time": float(elapsed),
        "visit_status": visit_status,
        "visited_order": visited_order,
    }
