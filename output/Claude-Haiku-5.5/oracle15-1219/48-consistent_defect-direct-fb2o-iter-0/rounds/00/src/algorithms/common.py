"""Shared helpers used by the maze generation and solving algorithms.

Coordinate convention: every coordinate is a [row, column] pair.
Maze convention: 0 = passable path, 1 = wall.
"""

from collections import deque

import numpy as np

from config import (
    ALGORITHM_ALIASES,
    MAX_MAZE_DIMENSION,
    MAZE_PATH_VALUE,
    MIN_MAZE_DIMENSION,
)

DIRECTIONS = ((-1, 0), (1, 0), (0, -1), (0, 1))


def is_int_like(value):
    """Return True for Python/numpy integers (booleans excluded)."""
    return isinstance(value, (int, np.integer)) and not isinstance(value, (bool, np.bool_))


def normalize_algorithm_name(name, allowed):
    """Normalize an algorithm name and check it is supported."""
    if not isinstance(name, str):
        raise ValueError(f"Algorithm name must be a string, got {type(name).__name__}.")
    key = name.strip().lower()
    key = ALGORITHM_ALIASES.get(key, key)
    if key not in allowed:
        raise ValueError(
            f"Unsupported algorithm '{name}'. Supported algorithms: {', '.join(allowed)}."
        )
    return key


def validate_maze_matrix(maze_matrix):
    """Validate a maze matrix and return it as a numpy array.

    Raises ValueError with a descriptive message for any invalid input.
    """
    if maze_matrix is None:
        raise ValueError("Maze matrix must not be None.")
    if isinstance(maze_matrix, np.ndarray):
        arr = maze_matrix
    else:
        try:
            arr = np.array(maze_matrix)
        except Exception as exc:  # noqa: BLE001 - report any conversion failure
            raise ValueError(f"Maze matrix cannot be converted to an array: {exc}") from exc
    if arr.size == 0:
        raise ValueError("Maze matrix is empty.")
    if arr.ndim != 2:
        raise ValueError(f"Maze matrix must be 2-dimensional, got shape {arr.shape}.")
    if arr.dtype.kind not in "biuf":
        raise ValueError(f"Maze matrix must contain numeric values, got dtype {arr.dtype}.")
    if np.any((arr != 0) & (arr != 1)):
        raise ValueError("Maze matrix may only contain 0 (path) and 1 (wall) values.")
    return arr


def parse_point(point, shape, name="point"):
    """Convert a [row, col] coordinate to a tuple of ints, checking bounds."""
    if point is None:
        raise ValueError(f"{name} must not be None.")
    if isinstance(point, (str, bytes)):
        raise ValueError(f"{name} must be a [row, col] coordinate, got {point!r}.")
    try:
        seq = list(point)
    except TypeError as exc:
        raise ValueError(f"{name} must be a [row, col] coordinate.") from exc
    if len(seq) != 2:
        raise ValueError(f"{name} must contain exactly 2 values [row, col], got {len(seq)}.")
    for value in seq:
        if not is_int_like(value):
            raise ValueError(f"{name} coordinates must be integers, got {value!r}.")
    row, col = int(seq[0]), int(seq[1])
    if not (0 <= row < shape[0] and 0 <= col < shape[1]):
        raise ValueError(
            f"{name} [{row}, {col}] is out of bounds for a maze of shape {tuple(shape)}."
        )
    return row, col


def prepare_search(maze_matrix, start_point, end_point):
    """Validate maze and endpoints for a search; returns (grid, start, end)."""
    grid = validate_maze_matrix(maze_matrix)
    start = parse_point(start_point, grid.shape, "start_point")
    end = parse_point(end_point, grid.shape, "end_point")
    if grid[start] != MAZE_PATH_VALUE:
        raise ValueError(f"start_point {list(start)} is a wall, not a passable cell.")
    if grid[end] != MAZE_PATH_VALUE:
        raise ValueError(f"end_point {list(end)} is a wall, not a passable cell.")
    return grid, start, end


def normalize_size(size):
    """Normalize a maze size (int or (rows, cols)) into a (rows, cols) tuple."""
    if isinstance(size, (int, np.integer)) and not isinstance(size, (bool, np.bool_)):
        dims = [int(size), int(size)]
    elif isinstance(size, (tuple, list, np.ndarray)) and len(size) == 2:
        dims = list(size)
    else:
        raise ValueError("Maze size must be an integer or a (rows, cols) pair.")
    result = []
    for value in dims:
        if not is_int_like(value):
            raise ValueError(f"Maze size must contain integers, got {value!r}.")
        value = int(value)
        if value < 0:
            raise ValueError(f"Maze size must be positive, got {value}.")
        if value < MIN_MAZE_DIMENSION:
            raise ValueError(
                f"Maze size must be at least {MIN_MAZE_DIMENSION}, got {value}."
            )
        if value > MAX_MAZE_DIMENSION:
            raise ValueError(
                f"Maze size must not exceed {MAX_MAZE_DIMENSION}, got {value}."
            )
        result.append(value)
    return result[0], result[1]


def resolve_cell_start(start_point, rows, cols):
    """Map a requested start coordinate onto a maze cell index (ci, cj).

    Cells live at odd matrix positions (2*ci+1, 2*cj+1). The requested point
    must lie inside the matrix; it is snapped to the nearest cell.
    """
    row, col = parse_point(start_point, (rows, cols), "start_point")
    cell_rows = (rows - 1) // 2
    cell_cols = (cols - 1) // 2
    ci = min(max((row - 1) // 2, 0), cell_rows - 1)
    cj = min(max((col - 1) // 2, 0), cell_cols - 1)
    return ci, cj


def neighbors_of(grid, row, col):
    """Yield passable 4-neighbours of (row, col) in a fixed order."""
    rows, cols = grid.shape
    for dr, dc in DIRECTIONS:
        nr, nc = row + dr, col + dc
        if 0 <= nr < rows and 0 <= nc < cols and grid[nr, nc] == MAZE_PATH_VALUE:
            yield (nr, nc)


def bfs_distances(grid, start):
    """Breadth-first distances from start. Returns (dist dict, visiting order list)."""
    dist = {start: 0}
    order = [start]
    queue = deque([start])
    while queue:
        node = queue.popleft()
        for nb in neighbors_of(grid, node[0], node[1]):
            if nb not in dist:
                dist[nb] = dist[node] + 1
                order.append(nb)
                queue.append(nb)
    return dist, order


def farthest_cell(grid, start):
    """Return [row, col] of the passable cell farthest (in steps) from start."""
    _, order = bfs_distances(grid, start)
    far = order[-1]
    return [int(far[0]), int(far[1])]


def count_components(grid):
    """Count connected components of passable cells."""
    seen = np.zeros(grid.shape, dtype=bool)
    count = 0
    for row, col in np.argwhere(grid == MAZE_PATH_VALUE):
        row, col = int(row), int(col)
        if seen[row, col]:
            continue
        count += 1
        _, order = bfs_distances(grid, (row, col))
        for r, c in order:
            seen[r, c] = True
    return count


def reconstruct_path(parent, end):
    """Rebuild the start->end path from a parent map (start has parent None)."""
    path = []
    node = end
    while node is not None:
        path.append(node)
        node = parent[node]
    path.reverse()
    return path


def make_result(algorithm, found, path, explored, elapsed, visit_order):
    """Build the standard solver result dictionary."""
    return {
        "algorithm": algorithm,
        "found_solution": bool(found),
        "path": [[int(r), int(c)] for r, c in path],
        "explored_nodes_count": int(explored),
        "path_length": len(path),
        "search_time": float(elapsed),
        "visit_order": [[int(r), int(c)] for r, c in visit_order],
    }
