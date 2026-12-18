"""Shared helpers for maze generation and pathfinding algorithms."""

import numpy as np

NEIGHBOR_OFFSETS = ((-1, 0), (1, 0), (0, -1), (0, 1))
MIN_MAZE_SIZE = 3


def normalize_point(point, name="point"):
    """Convert a [row, column] pair into a tuple of Python ints.

    Raises ValueError with a descriptive message for invalid input.
    """
    if isinstance(point, np.ndarray):
        point = point.tolist()
    if not isinstance(point, (list, tuple)) or len(point) != 2:
        raise ValueError(f"{name} must be a [row, column] pair, got {point!r}")
    row, col = point
    for value in (row, col):
        if isinstance(value, bool) or not isinstance(value, (int, np.integer)):
            raise ValueError(f"{name} components must be integers, got {point!r}")
    return (int(row), int(col))


def check_maze_matrix(maze_matrix):
    """Return an error message if the matrix is unusable, otherwise None."""
    if not isinstance(maze_matrix, np.ndarray):
        return f"maze_matrix must be a numpy.ndarray, got {type(maze_matrix).__name__}"
    if maze_matrix.size == 0:
        return "maze_matrix is empty"
    if maze_matrix.ndim != 2:
        return f"maze_matrix must be two-dimensional, got {maze_matrix.ndim} dimension(s)"
    if maze_matrix.dtype.kind not in ("b", "i", "u", "f"):
        return f"maze_matrix must contain numeric values, got dtype {maze_matrix.dtype}"
    return None


def prepare_search(maze_matrix, start_point, end_point):
    """Validate search inputs.

    Returns (open_mask, start, end, error). open_mask is a boolean array that
    is True for path cells (value 0). error is None on success.
    """
    error = check_maze_matrix(maze_matrix)
    if error is not None:
        return None, None, None, error
    try:
        start = normalize_point(start_point, "start_point")
        end = normalize_point(end_point, "end_point")
    except ValueError as exc:
        return None, None, None, str(exc)

    rows, cols = maze_matrix.shape
    for name, (row, col) in (("start_point", start), ("end_point", end)):
        if not (0 <= row < rows and 0 <= col < cols):
            return None, None, None, (
                f"{name} {[row, col]} is out of bounds for maze shape {(rows, cols)}"
            )

    open_mask = maze_matrix == 0
    for name, point in (("start_point", start), ("end_point", end)):
        if not open_mask[point]:
            return None, None, None, f"{name} {[point[0], point[1]]} is a wall"
    return open_mask, start, end, None


def iter_neighbors(open_mask, node):
    """Yield the 4-connected open neighbours of node."""
    rows, cols = open_mask.shape
    row, col = node
    for d_row, d_col in NEIGHBOR_OFFSETS:
        n_row, n_col = row + d_row, col + d_col
        if 0 <= n_row < rows and 0 <= n_col < cols and open_mask[n_row, n_col]:
            yield (n_row, n_col)


def reconstruct_path(parent, end):
    """Build a [row, column] list from start to end using parent links."""
    path = []
    node = end
    while node is not None:
        path.append(node)
        node = parent[node]
    path.reverse()
    return [[int(row), int(col)] for row, col in path]


def make_result(algorithm, found, path, explored, elapsed, error=None):
    """Build the standard pathfinding result dictionary."""
    return {
        "algorithm": algorithm,
        "found_solution": bool(found),
        "path": path,
        "explored_nodes_count": int(explored),
        "path_length": len(path),
        "search_time": float(elapsed),
        "error": error,
    }


def failure_result(algorithm, error):
    """Build a failed pathfinding result carrying an error message."""
    return make_result(algorithm, False, [], 0, 0.0, error)


# ---------------------------------------------------------------------------
# Generation helpers
# ---------------------------------------------------------------------------

DIRECTIONS = ((-1, 0), (1, 0), (0, -1), (0, 1))


def cell_count(size):
    """Number of logical cells along one axis for a matrix of the given size."""
    return (size - 1) // 2


def last_cell_index(size):
    """Largest matrix index occupied by a logical cell."""
    return 2 * cell_count(size) - 1


def _snap_index(value, size):
    """Move an index onto a cell index (odd positions) inside the maze."""
    if value % 2 == 1:
        return value
    if value + 1 <= last_cell_index(size):
        return value + 1
    return value - 1


def validate_generation_request(size, start_point=None):
    """Validate generation inputs.

    Returns (size, snapped_start, error). snapped_start is a (row, col) tuple
    on an open cell of the generated matrix.
    """
    if isinstance(size, bool) or not isinstance(size, (int, np.integer)):
        return None, None, f"size must be an integer, got {size!r}"
    size = int(size)
    if size < MIN_MAZE_SIZE:
        return None, None, f"size must be at least {MIN_MAZE_SIZE}, got {size}"
    if start_point is None:
        start_point = [0, 0]
    try:
        row, col = normalize_point(start_point, "start_point")
    except ValueError as exc:
        return None, None, str(exc)
    if not (0 <= row < size and 0 <= col < size):
        return None, None, (
            f"start_point {[row, col]} is out of bounds for maze size {size}"
        )
    return size, (_snap_index(row, size), _snap_index(col, size)), None


def build_generation_result(algorithm, maze, start, end, elapsed):
    """Build the standard generator result dictionary."""
    return {
        "algorithm": algorithm,
        "maze_matrix": maze,
        "start_point": [int(start[0]), int(start[1])],
        "end_point": [int(end[0]), int(end[1])],
        "generation_time": float(elapsed),
    }
