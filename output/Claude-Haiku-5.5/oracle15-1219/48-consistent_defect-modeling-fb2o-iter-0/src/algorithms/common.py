"""Shared helpers: input validation, lattice utilities, and the solver base class."""

from __future__ import annotations

from dataclasses import dataclass
from time import perf_counter

import numpy as np

DIRECTIONS = ((-1, 0), (1, 0), (0, -1), (0, 1))
MAX_MAZE_DIMENSION = 2001


@dataclass
class SearchResult:
    """Outcome of one pathfinding run.

    path: list of [row, column] coordinates from start to end (empty if not found).
    path_length: number of coordinates in the path (0 if not found).
    """

    path: list
    nodes_explored: int
    search_time: float
    path_length: int
    found: bool = True


def is_plain_int(value) -> bool:
    """Return True for Python or numpy integers that are not booleans."""
    return isinstance(value, (int, np.integer)) and not isinstance(value, (bool, np.bool_))


def parse_size(size) -> tuple[int, int]:
    """Convert an int or (rows, columns) pair into a validated tuple."""
    if is_plain_int(size):
        rows = cols = int(size)
    else:
        try:
            items = list(size)
        except TypeError as exc:
            raise ValueError(
                f"size must be an integer or a (rows, columns) pair, got {size!r}"
            ) from exc
        if len(items) != 2 or not all(is_plain_int(v) for v in items):
            raise ValueError(f"size must contain exactly two integers, got {size!r}")
        rows, cols = int(items[0]), int(items[1])
    if rows < 1 or cols < 1:
        raise ValueError(f"maze size must be positive, got rows={rows}, columns={cols}")
    if rows > MAX_MAZE_DIMENSION or cols > MAX_MAZE_DIMENSION:
        raise ValueError(
            f"maze dimensions must not exceed {MAX_MAZE_DIMENSION}, got {(rows, cols)}"
        )
    return rows, cols


def ensure_maze(maze_matrix) -> np.ndarray:
    """Return the maze as a 2-D numeric array with values 0 (path) and 1 (wall).

    Raises ValueError with a descriptive message for invalid input.
    """
    if maze_matrix is None:
        raise ValueError("maze matrix must not be None")
    try:
        arr = np.asarray(maze_matrix)
    except Exception as exc:  # ragged or otherwise unconvertible input
        raise ValueError(f"maze matrix could not be converted to an array: {exc}") from exc
    if arr.size == 0:
        raise ValueError("maze matrix is empty")
    if arr.ndim != 2:
        raise ValueError(f"maze matrix must be 2-dimensional, got shape {arr.shape}")
    if not (np.issubdtype(arr.dtype, np.integer) or np.issubdtype(arr.dtype, np.bool_)):
        raise ValueError(f"maze matrix must contain numeric values, got dtype {arr.dtype}")
    if not np.isin(arr, (0, 1)).all():
        raise ValueError("maze matrix must contain only 0 (path) and 1 (wall) values")
    return arr


def to_coord(point, name: str = "point") -> tuple[int, int]:
    """Convert a [row, column] pair into a tuple of Python ints."""
    if point is None:
        raise ValueError(f"{name} must not be None")
    if isinstance(point, (str, bytes, dict)):
        raise ValueError(f"{name} must be a [row, column] pair, got {point!r}")
    try:
        items = list(point)
    except TypeError as exc:
        raise ValueError(f"{name} must be a [row, column] pair, got {point!r}") from exc
    if len(items) != 2:
        raise ValueError(f"{name} must contain exactly two coordinates, got {point!r}")
    for value in items:
        if not is_plain_int(value):
            raise ValueError(f"{name} coordinates must be integers, got {value!r}")
    return int(items[0]), int(items[1])


def validate_endpoints(arr: np.ndarray, start_point, end_point):
    """Validate start and end coordinates against the maze bounds and open cells."""
    start = to_coord(start_point, "start_point")
    end = to_coord(end_point, "end_point")
    rows, cols = arr.shape
    for name, (r, c) in (("start_point", start), ("end_point", end)):
        if not (0 <= r < rows and 0 <= c < cols):
            raise ValueError(
                f"{name} {[r, c]} is out of bounds for maze of shape {(rows, cols)}"
            )
        if arr[r, c] != 0:
            raise ValueError(
                f"{name} {[r, c]} is a wall (value 1); it must be a path cell (value 0)"
            )
    return start, end


def manhattan(a, b) -> int:
    """Manhattan distance between two (row, column) cells."""
    return abs(a[0] - b[0]) + abs(a[1] - b[1])


def open_neighbors(arr: np.ndarray, cell):
    """Yield in-bounds neighbours of cell whose value is 0 (path)."""
    r, c = cell
    rows, cols = arr.shape
    for dr, dc in DIRECTIONS:
        nr, nc = r + dr, c + dc
        if 0 <= nr < rows and 0 <= nc < cols and arr[nr, nc] == 0:
            yield (nr, nc)


def reconstruct_path(parent: dict, end) -> list:
    """Follow parent links from end back to start and return start..end."""
    path = []
    current = end
    while current is not None:
        path.append(current)
        current = parent[current]
    path.reverse()
    return path


def reachable_cells(arr: np.ndarray, start) -> set:
    """Return the set of path cells reachable from start."""
    seen = {start}
    stack = [start]
    while stack:
        current = stack.pop()
        for nb in open_neighbors(arr, current):
            if nb not in seen:
                seen.add(nb)
                stack.append(nb)
    return seen


def count_components(arr: np.ndarray) -> int:
    """Count connected components formed by path cells (value 0)."""
    arr = np.asarray(arr)
    seen = np.zeros(arr.shape, dtype=bool)
    components = 0
    for r, c in np.argwhere(arr == 0):
        if seen[r, c]:
            continue
        components += 1
        seen[r, c] = True
        stack = [(int(r), int(c))]
        while stack:
            current = stack.pop()
            for nb in open_neighbors(arr, current):
                if not seen[nb]:
                    seen[nb] = True
                    stack.append(nb)
    return components


def lattice_axis_count(length: int, parity: int) -> int:
    """Number of lattice cells along an axis whose indices share the given parity."""
    return len(range(parity, length, 2))


def _snap_axis(value: int, parity: int, length: int) -> int:
    if value % 2 == parity:
        return value
    if value + 1 < length:
        return value + 1
    return value - 1


def prepare_lattice(size, start_point, parity: int):
    """Validate size and start, snap start onto the lattice, and compute the end cell.

    Returns (rows, cols, start, end, cell_rows, cell_cols).
    """
    rows, cols = parse_size(size)
    r, c = to_coord(start_point, "start_point")
    if not (0 <= r < rows and 0 <= c < cols):
        raise ValueError(
            f"start_point {[r, c]} is out of bounds for maze of shape {(rows, cols)}"
        )
    cell_rows = lattice_axis_count(rows, parity)
    cell_cols = lattice_axis_count(cols, parity)
    if cell_rows == 0 or cell_cols == 0:
        raise ValueError(f"maze size {(rows, cols)} is too small for this generator")
    r = _snap_axis(r, parity, rows)
    c = _snap_axis(c, parity, cols)
    end = (parity + 2 * (cell_rows - 1), parity + 2 * (cell_cols - 1))
    return rows, cols, (r, c), end, cell_rows, cell_cols


class BaseSolver:
    """Template for pathfinders: validates input, times the search, builds the result."""

    name = "base"

    def solve(self, maze_matrix, start_point, end_point) -> SearchResult:
        arr = ensure_maze(maze_matrix)
        start, end = validate_endpoints(arr, start_point, end_point)
        begin = perf_counter()
        path, explored = self._search(arr, start, end)
        elapsed = perf_counter() - begin
        return SearchResult(
            path=[[int(r), int(c)] for r, c in path],
            nodes_explored=int(explored),
            search_time=float(elapsed),
            path_length=len(path),
            found=bool(path),
        )

    def _search(self, arr: np.ndarray, start, end):
        raise NotImplementedError
