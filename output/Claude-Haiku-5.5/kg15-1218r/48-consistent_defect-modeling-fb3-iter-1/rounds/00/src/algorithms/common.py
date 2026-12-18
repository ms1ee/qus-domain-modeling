"""Shared helpers for the maze generation and solving algorithms.

Maze convention used throughout the project:
    0 -> path (open cell)
    1 -> wall
Coordinates are always [row, column] pairs.
"""

from collections import deque

import numpy as np

DIRECTIONS = ((-1, 0), (1, 0), (0, -1), (0, 1))
MIN_MAZE_DIMENSION = 3
PATH_VALUE = 0
WALL_VALUE = 1


def normalize_name(name):
    """Normalize an algorithm name, e.g. 'A*' -> 'astar', 'DFS' -> 'dfs'."""
    if not isinstance(name, str):
        return None
    key = name.strip().lower().replace("*", "star")
    for ch in ("_", "-", " "):
        key = key.replace(ch, "")
    return key


def as_int(value, name):
    """Convert value to int, rejecting booleans and non-integers."""
    if isinstance(value, bool) or not isinstance(value, (int, np.integer)):
        raise ValueError(f"{name} must contain integers, got {value!r}")
    return int(value)


def parse_size(size):
    """Parse a maze size given as an int or a (rows, cols) pair.

    Raises:
        ValueError: for negative, too small, or malformed sizes.
    """
    if isinstance(size, bool):
        raise ValueError("size must be an integer or a (rows, cols) pair, not a boolean")
    if isinstance(size, np.ndarray):
        size = size.tolist()
    if isinstance(size, (int, np.integer)):
        value = as_int(size, "size")
        if value < 0:
            raise ValueError(f"negative maze size is not allowed: {value}")
        rows = cols = value
    elif isinstance(size, (list, tuple)) and len(size) == 2:
        rows = as_int(size[0], "size")
        cols = as_int(size[1], "size")
    else:
        raise ValueError(f"size must be an integer or a (rows, cols) pair, got {size!r}")
    if rows < 0 or cols < 0:
        raise ValueError(f"negative maze size is not allowed: {size!r}")
    if rows < MIN_MAZE_DIMENSION or cols < MIN_MAZE_DIMENSION:
        raise ValueError(
            f"maze size must be at least {MIN_MAZE_DIMENSION}x{MIN_MAZE_DIMENSION}, got {size!r}"
        )
    return rows, cols


def parse_point(point, shape, name="point"):
    """Parse a [row, column] coordinate and check that it lies inside shape.

    Raises:
        ValueError: if the point is malformed or out of bounds.
    """
    if point is None:
        raise ValueError(f"{name} must not be None")
    if isinstance(point, np.ndarray):
        point = point.tolist()
    if not isinstance(point, (list, tuple)) or len(point) != 2:
        raise ValueError(f"{name} must be a [row, column] coordinate pair, got {point!r}")
    row = as_int(point[0], name)
    col = as_int(point[1], name)
    if not (0 <= row < shape[0] and 0 <= col < shape[1]):
        raise ValueError(
            f"{name} [{row}, {col}] is out of bounds for a maze of shape {tuple(shape)}"
        )
    return row, col


def to_matrix(maze_matrix, name="maze_matrix"):
    """Convert input to a validated 2D integer numpy array with values 0/1.

    Raises:
        ValueError: for None, empty, non-2D, non-integer or invalid-valued input.
    """
    if maze_matrix is None:
        raise ValueError(f"{name} must not be None")
    if isinstance(maze_matrix, np.ndarray):
        grid = maze_matrix
    elif isinstance(maze_matrix, (list, tuple)):
        try:
            grid = np.array(maze_matrix)
        except Exception as exc:  # pragma: no cover - numpy error types vary
            raise ValueError(f"{name} could not be converted to an array: {exc}") from exc
    else:
        raise ValueError(
            f"{name} must be a numpy.ndarray or nested list, got {type(maze_matrix).__name__}"
        )
    if grid.size == 0:
        raise ValueError(f"{name} is empty")
    if grid.ndim != 2:
        raise ValueError(f"{name} must be two-dimensional, got {grid.ndim} dimension(s)")
    if grid.dtype.kind not in ("i", "u"):
        raise ValueError(f"{name} must contain integer values, got dtype {grid.dtype}")
    if not np.isin(grid, (PATH_VALUE, WALL_VALUE)).all():
        raise ValueError(f"{name} may only contain 0 (path) and 1 (wall) values")
    return grid


def validate_search_inputs(maze_matrix, start_point, end_point):
    """Validate maze, start and end for a search. Returns (grid, start, end).

    Raises:
        ValueError: for any invalid input.
    """
    grid = to_matrix(maze_matrix)
    start = parse_point(start_point, grid.shape, "start_point")
    end = parse_point(end_point, grid.shape, "end_point")
    if grid[start] != PATH_VALUE:
        raise ValueError(f"start_point {list(start)} is a wall cell")
    if grid[end] != PATH_VALUE:
        raise ValueError(f"end_point {list(end)} is a wall cell")
    return grid, start, end


def iter_neighbors(node, shape):
    """Yield the in-bounds 4-neighbours of node."""
    row, col = node
    for d_row, d_col in DIRECTIONS:
        n_row, n_col = row + d_row, col + d_col
        if 0 <= n_row < shape[0] and 0 <= n_col < shape[1]:
            yield (n_row, n_col)


def reconstruct_path(parents, end):
    """Build a path from end back to start using a parent map.

    The returned list is ordered from end to start, each item [row, col].
    """
    path = []
    node = end
    while node is not None:
        path.append([int(node[0]), int(node[1])])
        node = parents[node]
    return path


def build_result(algorithm, path, explored, elapsed):
    """Build the standard successful search result dictionary."""
    return {
        "algorithm": algorithm,
        "found_solution": len(path) > 0,
        "path": path,
        "explored_nodes_count": int(explored),
        "path_length": len(path),
        "search_time": float(elapsed),
        "error": None,
    }


def failure_result(algorithm, message, elapsed=0.0):
    """Build the standard failed search result dictionary."""
    return {
        "algorithm": str(algorithm),
        "found_solution": False,
        "path": [],
        "explored_nodes_count": 0,
        "path_length": 0,
        "search_time": float(elapsed),
        "error": message,
    }


def flood_fill(grid, start):
    """Return the set of open cells reachable from start (4-connectivity)."""
    seen = {start}
    queue = deque([start])
    while queue:
        node = queue.popleft()
        for neighbour in iter_neighbors(node, grid.shape):
            if neighbour not in seen and grid[neighbour] == PATH_VALUE:
                seen.add(neighbour)
                queue.append(neighbour)
    return seen


def count_open_components(grid):
    """Count connected components formed by open (0) cells."""
    visited = np.zeros(grid.shape, dtype=bool)
    count = 0
    for row, col in np.argwhere(grid == PATH_VALUE):
        start = (int(row), int(col))
        if visited[start]:
            continue
        count += 1
        for node in flood_fill(grid, start):
            visited[node] = True
    return count


def cell_grid_shape(rows, cols):
    """Shape of the logical cell grid. Cells live at even matrix indices."""
    return (rows + 1) // 2, (cols + 1) // 2


def resolve_start(start_point, shape, default):
    """Resolve a requested start point to an even (cell) matrix position.

    Odd coordinates are snapped down to the enclosing cell.
    """
    point = default if start_point is None else start_point
    row, col = parse_point(point, shape, "start_point")
    return row - row % 2, col - col % 2


def end_position(rows, cols):
    """Position of the bottom-right logical cell (the maze end point)."""
    cell_rows, cell_cols = cell_grid_shape(rows, cols)
    return 2 * (cell_rows - 1), 2 * (cell_cols - 1)
