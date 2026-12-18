"""Shared helpers for maze generation, solving, validation and analysis.

Conventions used throughout the project:
    * Maze matrices are 2-D numpy arrays. 0 = path (open cell), 1 = wall.
    * Coordinates are [row, column] pairs.
    * Generated maze shapes are always odd in both dimensions; the cell
      grid lives at odd matrix positions and walls at even positions.
"""

from collections import deque

import numpy as np

from config import MAX_MAZE_SIZE, MIN_MAZE_SIZE

# Neighbour offsets in order: North, East, South, West.
NEIGHBOR_OFFSETS = ((-1, 0), (0, 1), (1, 0), (0, -1))


def _is_int(value):
    """Return True for Python or numpy integers, excluding booleans."""
    return isinstance(value, (int, np.integer)) and not isinstance(value, (bool, np.bool_))


def validate_size(size):
    """Normalise a maze size argument to a (rows, cols) tuple of ints.

    Raises:
        TypeError: if size is not an integer or a pair of integers.
        ValueError: if a dimension is outside the supported range.
    """
    if _is_int(size):
        rows = cols = int(size)
    elif isinstance(size, (list, tuple, np.ndarray)) and len(size) == 2:
        rows, cols = size[0], size[1]
        if not (_is_int(rows) and _is_int(cols)):
            raise TypeError(f"size pair must contain integers, got {size!r}")
        rows, cols = int(rows), int(cols)
    else:
        raise TypeError(f"size must be an integer or a pair [rows, cols], got {size!r}")

    for name, value in (("rows", rows), ("cols", cols)):
        if value < MIN_MAZE_SIZE:
            raise ValueError(
                f"maze size {name} must be at least {MIN_MAZE_SIZE}, got {value}"
            )
        if value > MAX_MAZE_SIZE:
            raise ValueError(
                f"maze size {name} must be at most {MAX_MAZE_SIZE}, got {value}"
            )
    return rows, cols


def effective_shape(rows, cols):
    """Return the odd matrix shape actually used for a requested size.

    An even requested dimension is reduced by one so that the cell grid
    fits exactly, e.g. 10 -> 9.
    """
    return 2 * ((rows - 1) // 2) + 1, 2 * ((cols - 1) // 2) + 1


def parse_point(point, name="point"):
    """Convert a [row, col] coordinate into a tuple of Python ints.

    Raises:
        ValueError: if point is None or does not have exactly two entries.
        TypeError: if point is not a sequence or contains non-integers.
    """
    if point is None:
        raise ValueError(f"{name} must not be None")
    if isinstance(point, (str, bytes, dict)) or not isinstance(point, (list, tuple, np.ndarray)):
        raise TypeError(f"{name} must be a [row, col] list or tuple, got {type(point).__name__}")
    if len(point) != 2:
        raise ValueError(f"{name} must have exactly 2 coordinates, got {len(point)}")
    row, col = point[0], point[1]
    if not (_is_int(row) and _is_int(col)):
        raise TypeError(f"{name} coordinates must be integers, got {point!r}")
    return int(row), int(col)


def check_bounds(cell, rows, cols, name="point"):
    """Raise ValueError if cell lies outside a rows x cols matrix."""
    row, col = cell
    if not (0 <= row < rows and 0 <= col < cols):
        raise ValueError(
            f"{name} {[row, col]} is out of bounds for maze of shape ({rows}, {cols})"
        )


def _snap(value, limit):
    """Move an even matrix index onto the nearest odd (cell) index."""
    if value % 2 == 1:
        return value
    return value + 1 if value + 1 < limit else value - 1


def snap_to_cell(cell, rows, cols):
    """Snap a matrix coordinate to the nearest cell position (odd indices)."""
    row, col = cell
    return _snap(row, rows), _snap(col, cols)


def prepare_maze(maze_matrix):
    """Validate a maze matrix and return it as a 2-D numpy array.

    Raises:
        TypeError: for unsupported container types or non-integer dtypes.
        ValueError: for empty matrices, wrong dimensionality or values
            other than 0 and 1.
    """
    if isinstance(maze_matrix, np.ndarray):
        arr = maze_matrix
    elif isinstance(maze_matrix, (list, tuple)):
        try:
            arr = np.array(maze_matrix)
        except (ValueError, TypeError) as exc:
            raise TypeError(f"maze matrix is not rectangular: {exc}") from exc
    else:
        raise TypeError(
            "maze_matrix must be a numpy.ndarray or a list of lists, "
            f"got {type(maze_matrix).__name__}"
        )
    if arr.size == 0:
        raise ValueError("maze matrix is empty")
    if arr.dtype.kind not in "biu":
        raise TypeError(
            f"maze matrix must contain integer values, got dtype {arr.dtype}"
        )
    if arr.ndim != 2:
        raise ValueError(f"maze matrix must be 2-dimensional, got {arr.ndim} dimensions")
    if arr.dtype.kind == "b":
        arr = arr.astype(np.uint8)
    if not np.isin(arr, (0, 1)).all():
        raise ValueError("maze matrix may only contain 0 (path) and 1 (wall) values")
    return arr


def resolve_open_point(maze, point, name="point"):
    """Parse a coordinate and verify it is inside the maze and on a path."""
    row, col = parse_point(point, name)
    check_bounds((row, col), maze.shape[0], maze.shape[1], name)
    if maze[row, col] != 0:
        raise ValueError(
            f"{name} {[row, col]} is a wall (value 1); it must be a path cell (value 0)"
        )
    return row, col


def resolve_endpoints(maze, start_point, end_point):
    """Return validated (start, end) tuples for a maze."""
    start = resolve_open_point(maze, start_point, "start_point")
    end = resolve_open_point(maze, end_point, "end_point")
    return start, end


def open_neighbors(maze, cell):
    """Return in-bounds path neighbours of a cell, in N, E, S, W order."""
    rows, cols = maze.shape
    row, col = cell
    result = []
    for d_row, d_col in NEIGHBOR_OFFSETS:
        n_row, n_col = row + d_row, col + d_col
        if 0 <= n_row < rows and 0 <= n_col < cols and maze[n_row, n_col] == 0:
            result.append((n_row, n_col))
    return result


def bfs_distances(maze, start):
    """Return a dict mapping each cell reachable from start to its distance."""
    dist = {start: 0}
    queue = deque([start])
    while queue:
        current = queue.popleft()
        for neighbor in open_neighbors(maze, current):
            if neighbor not in dist:
                dist[neighbor] = dist[current] + 1
                queue.append(neighbor)
    return dist


def reconstruct_path(parent, end):
    """Rebuild the route from the start (parent None) to end as a list of tuples."""
    route = []
    node = end
    while node is not None:
        route.append(node)
        node = parent[node]
    route.reverse()
    return route


def path_to_list(cells):
    """Convert a sequence of (row, col) tuples into a list of [row, col] lists."""
    return [[int(row), int(col)] for row, col in cells]


def build_result(found, path_cells, explored, path_length, search_time):
    """Build the standard solver result dictionary."""
    return {
        "found_solution": bool(found),
        "path": path_to_list(path_cells),
        "explored_nodes_count": int(explored),
        "path_length": int(path_length),
        "search_time": float(search_time),
    }
