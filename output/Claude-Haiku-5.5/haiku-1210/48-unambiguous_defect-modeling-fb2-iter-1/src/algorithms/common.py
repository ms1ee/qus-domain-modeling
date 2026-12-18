"""Shared validation helpers, grid utilities and constants.

Maze convention: a 2-D array where 0 = open path and 1 = wall.
Coordinates are always [row, column].
"""

import numpy as np

PATH_VALUE = 0
WALL_VALUE = 1
DIRECTIONS = ((-1, 0), (1, 0), (0, -1), (0, 1))
MIN_MAZE_SIZE = 3


def is_plain_int(value):
    """Return True for Python/numpy integers that are not booleans."""
    return isinstance(value, (int, np.integer)) and not isinstance(value, (bool, np.bool_))


def parse_size(size):
    """Convert size (int or (rows, cols)) into (rows, cols).

    Raises ValueError with a descriptive message for invalid sizes.
    """
    if is_plain_int(size):
        rows = cols = int(size)
    elif isinstance(size, (list, tuple)) and len(size) == 2 and all(is_plain_int(v) for v in size):
        rows, cols = int(size[0]), int(size[1])
    else:
        raise ValueError("size must be an integer or a (rows, columns) pair of integers")
    if rows < MIN_MAZE_SIZE or cols < MIN_MAZE_SIZE:
        raise ValueError(
            f"maze size must be at least {MIN_MAZE_SIZE} in each dimension, got ({rows}, {cols})"
        )
    return rows, cols


def parse_point(point, rows=None, cols=None, name="point"):
    """Convert a [row, column] sequence into a (row, column) tuple of ints.

    If rows and cols are given, bounds are checked.
    """
    if point is None or isinstance(point, (str, bytes)):
        raise ValueError(f"{name} must be a sequence [row, column]")
    try:
        values = list(point)
    except TypeError as exc:
        raise ValueError(f"{name} must be a sequence [row, column]") from exc
    if len(values) != 2:
        raise ValueError(f"{name} must contain exactly two coordinates [row, column], got {len(values)}")
    if not all(is_plain_int(v) for v in values):
        raise ValueError(f"{name} coordinates must be integers, got {values}")
    row, col = int(values[0]), int(values[1])
    if rows is not None and cols is not None and not (0 <= row < rows and 0 <= col < cols):
        raise ValueError(
            f"{name} {[row, col]} is out of bounds for a maze of shape ({rows}, {cols})"
        )
    return row, col


def check_maze_format(maze_matrix):
    """Check that maze_matrix is a non-empty 2-D numeric array with only 0/1 values.

    Returns (array_or_None, error_message_or_None).
    """
    if maze_matrix is None:
        return None, "maze_matrix must not be None"
    try:
        arr = np.asarray(maze_matrix)
    except Exception as exc:  # numpy raises several exception types for ragged input
        return None, f"maze_matrix cannot be converted to an array: {exc}"
    if arr.size == 0:
        return None, "maze_matrix is empty"
    if arr.ndim != 2:
        return None, f"maze_matrix must be 2-dimensional, got {arr.ndim} dimension(s)"
    if arr.dtype.kind not in "biuf":
        return None, f"maze_matrix must contain numeric values, got dtype '{arr.dtype}'"
    if not np.isin(arr, (PATH_VALUE, WALL_VALUE)).all():
        return None, "maze_matrix values must be only 0 (path) or 1 (wall)"
    return arr, None


def validate_maze_matrix(maze_matrix):
    """Return a validated numpy array or raise ValueError with the reason."""
    arr, error = check_maze_format(maze_matrix)
    if error is not None:
        raise ValueError(error)
    return arr


def validate_search_inputs(maze_matrix, start_point, end_point):
    """Validate maze, start and end for a search.

    Returns (maze_array, start_tuple, end_tuple). Raises ValueError on problems.
    """
    maze = validate_maze_matrix(maze_matrix)
    rows, cols = maze.shape
    start = parse_point(start_point, rows, cols, "start_point")
    end = parse_point(end_point, rows, cols, "end_point")
    if maze[start] != PATH_VALUE:
        raise ValueError(f"start_point {list(start)} is a wall")
    if maze[end] != PATH_VALUE:
        raise ValueError(f"end_point {list(end)} is a wall")
    return maze, start, end


def open_neighbors(grid, node):
    """Return the 4-connected open neighbours of node in a list-of-lists grid."""
    rows = len(grid)
    cols = len(grid[0])
    r, c = node
    result = []
    for dr, dc in DIRECTIONS:
        nr, nc = r + dr, c + dc
        if 0 <= nr < rows and 0 <= nc < cols and grid[nr][nc] == PATH_VALUE:
            result.append((nr, nc))
    return result


def reconstruct_path(parents, end):
    """Rebuild a start-to-end path from a parent dictionary."""
    path = []
    node = end
    while node is not None:
        path.append(node)
        node = parents[node]
    path.reverse()
    return path


def count_open_components(maze):
    """Count 4-connected regions of open cells in a maze."""
    grid = np.asarray(maze).tolist()
    rows = len(grid)
    if rows == 0:
        return 0
    cols = len(grid[0])
    seen = [[False] * cols for _ in range(rows)]
    count = 0
    for r in range(rows):
        for c in range(cols):
            if grid[r][c] == PATH_VALUE and not seen[r][c]:
                count += 1
                seen[r][c] = True
                stack = [(r, c)]
                while stack:
                    node = stack.pop()
                    for nr, nc in open_neighbors(grid, node):
                        if not seen[nr][nc]:
                            seen[nr][nc] = True
                            stack.append((nr, nc))
    return count
