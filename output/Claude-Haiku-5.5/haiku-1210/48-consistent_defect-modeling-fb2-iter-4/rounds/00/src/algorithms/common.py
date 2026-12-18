"""Shared helpers for maze generation, validation and search algorithms."""

import numpy as np

PATH_VALUE = 0
WALL_VALUE = 1
DIRECTIONS = ((-1, 0), (0, 1), (1, 0), (0, -1))


def normalize_size(size):
    """Convert size into a (rows, columns) tuple of positive integers."""
    if isinstance(size, bool):
        raise TypeError("size must be an integer or a (rows, columns) pair")
    if isinstance(size, (int, np.integer)):
        rows = cols = int(size)
    elif isinstance(size, (tuple, list, np.ndarray)) and len(size) == 2:
        for value in (size[0], size[1]):
            if isinstance(value, bool) or not isinstance(value, (int, np.integer)):
                raise TypeError("size entries must be integers")
        rows, cols = int(size[0]), int(size[1])
    else:
        raise TypeError("size must be an integer or a (rows, columns) pair")
    if rows <= 0 or cols <= 0:
        raise ValueError(f"maze size must be positive, got {rows}x{cols}")
    return rows, cols


def to_point(point, name="point"):
    """Convert a [row, column] pair into a list of Python ints."""
    if point is None:
        raise ValueError(f"{name} must not be None")
    if isinstance(point, np.ndarray):
        point = point.tolist()
    if not isinstance(point, (list, tuple)) or len(point) != 2:
        raise TypeError(f"{name} must be a [row, column] pair")
    row, col = point
    for value in (row, col):
        if isinstance(value, bool) or not isinstance(value, (int, np.integer)):
            raise TypeError(f"{name} must contain integer coordinates")
    return [int(row), int(col)]


def check_point_in_bounds(point, rows, cols, name="point"):
    """Raise ValueError when point lies outside a rows x cols grid."""
    if not (0 <= point[0] < rows and 0 <= point[1] < cols):
        raise ValueError(
            f"{name} {point} is out of bounds for a {rows}x{cols} maze"
        )


def prepare_maze(maze_matrix):
    """Validate a maze matrix and return it as a numpy array.

    Raises:
        ValueError: for None, empty, non-2D or out-of-range input.
        TypeError: for non-numeric or unconvertible input.
    """
    if maze_matrix is None:
        raise ValueError("maze_matrix must not be None")
    if not isinstance(maze_matrix, (np.ndarray, list, tuple)):
        raise TypeError(
            f"maze_matrix must be a numpy.ndarray or list, got {type(maze_matrix).__name__}"
        )
    try:
        array = np.asarray(maze_matrix)
    except (ValueError, TypeError) as exc:
        raise TypeError(f"maze_matrix cannot be converted to an array: {exc}") from exc
    if array.size == 0:
        raise ValueError("maze_matrix is empty")
    if array.ndim != 2:
        raise ValueError(
            f"maze_matrix must be 2-dimensional, got {array.ndim} dimensions"
        )
    if not (np.issubdtype(array.dtype, np.number) or np.issubdtype(array.dtype, np.bool_)):
        raise TypeError(f"maze_matrix must be numeric, got dtype {array.dtype}")
    if not np.all((array == PATH_VALUE) | (array == WALL_VALUE)):
        raise ValueError("maze_matrix may only contain 0 (path) and 1 (wall) values")
    return array


def validate_endpoints(maze, start_point, end_point):
    """Validate start and end points against a maze.

    Returns:
        tuple: ((row, col), (row, col)) for start and end.
    """
    start = to_point(start_point, "start_point")
    end = to_point(end_point, "end_point")
    rows, cols = maze.shape
    check_point_in_bounds(start, rows, cols, "start_point")
    check_point_in_bounds(end, rows, cols, "end_point")
    if maze[start[0], start[1]] != PATH_VALUE:
        raise ValueError(f"start_point {start} is a wall cell")
    if maze[end[0], end[1]] != PATH_VALUE:
        raise ValueError(f"end_point {end} is a wall cell")
    return (start[0], start[1]), (end[0], end[1])


def open_neighbors(maze, node):
    """Return the path neighbours of node in DIRECTIONS order."""
    rows, cols = maze.shape
    row, col = node
    result = []
    for d_row, d_col in DIRECTIONS:
        n_row, n_col = row + d_row, col + d_col
        if 0 <= n_row < rows and 0 <= n_col < cols and maze[n_row, n_col] == PATH_VALUE:
            result.append((n_row, n_col))
    return result


def reconstruct_path(parents, end):
    """Build a start-to-end node list from a parent map."""
    path = []
    node = end
    while node is not None:
        path.append(node)
        node = parents[node]
    path.reverse()
    return path


def to_list(path):
    """Convert a sequence of (row, col) tuples into lists of ints."""
    return [[int(row), int(col)] for row, col in path]


def search_failure(algorithm, message):
    """Build a failed search result dictionary."""
    return {
        "success": False,
        "error": message,
        "algorithm": algorithm,
        "found_solution": False,
        "path": [],
        "solution_path": [],
        "explored_nodes_count": 0,
        "path_length": 0,
        "search_time": 0.0,
    }


def build_search_result(algorithm, found, path, solution, explored, elapsed):
    """Build a successful search result dictionary.

    path_length is the number of steps (edges) in the solution path.
    """
    steps = len(solution) - 1 if found else 0
    return {
        "success": True,
        "error": None,
        "algorithm": algorithm,
        "found_solution": bool(found),
        "path": to_list(path),
        "solution_path": to_list(solution) if found else [],
        "explored_nodes_count": int(explored),
        "path_length": int(steps),
        "search_time": float(elapsed),
    }


def generation_failure(message):
    """Build a failed generation result dictionary."""
    return {
        "success": False,
        "error": message,
        "maze_matrix": None,
        "start_point": None,
        "end_point": None,
        "generation_time": 0.0,
    }


def lattice_shape(rows, cols, offset):
    """Return the number of lattice nodes along each axis.

    Nodes sit at matrix positions offset, offset+2, offset+4, ...
    """
    return max(0, (rows - offset + 1) // 2), max(0, (cols - offset + 1) // 2)


def node_position(i, j, offset):
    """Map lattice node index (i, j) to a matrix position."""
    return offset + 2 * i, offset + 2 * j


def snap_start(point, offset, node_rows, node_cols):
    """Map a matrix start point onto the nearest lattice node index."""
    row, col = point
    i = (row - offset) // 2 if row >= offset else 0
    j = (col - offset) // 2 if col >= offset else 0
    return min(i, node_rows - 1), min(j, node_cols - 1)


def farthest_node(start_i, start_j, node_rows, node_cols):
    """Return the lattice node farthest (Manhattan) from the start.

    Ties prefer later nodes in row-major order.
    """
    best = (start_i, start_j)
    best_distance = -1
    for i in range(node_rows):
        for j in range(node_cols):
            distance = abs(i - start_i) + abs(j - start_j)
            if distance >= best_distance:
                best, best_distance = (i, j), distance
    return best
