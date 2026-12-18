"""Shared helpers used by the maze generation and solving algorithms."""

from collections import deque

import numpy as np

# Order: up, down, left, right. Opposite direction of index d is d ^ 1.
DIRECTIONS = ((-1, 0), (1, 0), (0, -1), (0, 1))


def as_int(value, name):
    """Convert ``value`` to a Python int, rejecting bools and non-integers."""
    if isinstance(value, bool) or not isinstance(value, (int, np.integer)):
        raise ValueError(f"{name} must be an integer, got {type(value).__name__}")
    return int(value)


def normalize_size(size):
    """Return ``(rows, cols)`` for an int or a 2-item sequence.

    Raises:
        ValueError: for non-integer or non-positive dimensions.
    """
    if isinstance(size, (list, tuple, np.ndarray)):
        if len(size) != 2:
            raise ValueError("size must contain exactly two values (rows, cols)")
        rows = as_int(size[0], "rows")
        cols = as_int(size[1], "cols")
    else:
        rows = cols = as_int(size, "size")
    if rows <= 0 or cols <= 0:
        raise ValueError(f"maze size must be positive, got ({rows}, {cols})")
    return rows, cols


def normalize_point(point, rows, cols, name):
    """Return a ``(row, col)`` tuple after validating format and bounds.

    Raises:
        ValueError: if the point is malformed or out of bounds.
    """
    if point is None:
        raise ValueError(f"{name} must be provided")
    if not isinstance(point, (list, tuple, np.ndarray)) or len(point) != 2:
        raise ValueError(f"{name} must be a coordinate pair [row, column]")
    row = as_int(point[0], f"{name} row")
    col = as_int(point[1], f"{name} column")
    if not (0 <= row < rows and 0 <= col < cols):
        raise ValueError(
            f"{name} [{row}, {col}] is out of bounds for a maze of shape ({rows}, {cols})")
    return row, col


def to_list(point):
    """Convert a coordinate to the public ``[row, column]`` list format."""
    return [int(point[0]), int(point[1])]


def is_integer_dtype(dtype):
    """Return True for integer or boolean dtypes."""
    return bool(np.issubdtype(dtype, np.integer) or dtype == np.bool_)


def check_maze_matrix(maze_matrix):
    """Return an error message for an invalid maze matrix, or None if valid."""
    if maze_matrix is None:
        return "maze matrix is None"
    if not isinstance(maze_matrix, np.ndarray):
        return f"maze matrix must be a numpy.ndarray, got {type(maze_matrix).__name__}"
    if maze_matrix.size == 0:
        return "maze matrix is empty"
    if maze_matrix.ndim != 2:
        return f"maze matrix must be 2-dimensional, got {maze_matrix.ndim} dimension(s)"
    if not is_integer_dtype(maze_matrix.dtype):
        return f"maze matrix must have an integer or bool dtype, got {maze_matrix.dtype}"
    if not np.all((maze_matrix == 0) | (maze_matrix == 1)):
        return "maze matrix contains values other than 0 and 1"
    return None


def prepare_search(maze_matrix, start_point, end_point):
    """Validate matrix and endpoints for a search.

    Returns:
        tuple: (maze_matrix, start_tuple, end_tuple)

    Raises:
        ValueError: with a descriptive message on invalid input.
    """
    error = check_maze_matrix(maze_matrix)
    if error:
        raise ValueError(error)
    rows, cols = maze_matrix.shape
    start = normalize_point(start_point, rows, cols, "start_point")
    end = normalize_point(end_point, rows, cols, "end_point")
    return maze_matrix, start, end


def endpoint_error(maze, start, end):
    """Return an error message if an endpoint is a wall, else None."""
    if maze[start] != 0:
        return "start point is a wall (value 1), not a path cell"
    if maze[end] != 0:
        return "end point is a wall (value 1), not a path cell"
    return None


def iter_neighbors(position, rows, cols):
    """Yield in-bounds 4-connected neighbours of ``position``."""
    row, col = position
    for d_row, d_col in DIRECTIONS:
        n_row, n_col = row + d_row, col + d_col
        if 0 <= n_row < rows and 0 <= n_col < cols:
            yield n_row, n_col


def reconstruct_path(parents, start, end):
    """Rebuild a start-to-end path of ``[row, col]`` lists from parent links."""
    path = [end]
    node = end
    while node != start:
        node = parents[node]
        path.append(node)
    path.reverse()
    return [[int(r), int(c)] for r, c in path]


def make_result(path, explored_count, search_time, error_message=None, **extra):
    """Build the standard solver result dictionary."""
    result = {
        "found_solution": len(path) > 0,
        "path": path,
        "explored_nodes_count": int(explored_count),
        "path_length": len(path),
        "search_time": float(search_time),
        "error_message": error_message,
    }
    result.update(extra)
    return result


def bfs_distances(maze, start):
    """Return a matrix of shortest step distances from ``start`` (-1 if unreachable)."""
    rows, cols = maze.shape
    dist = np.full((rows, cols), -1, dtype=np.int64)
    dist[start] = 0
    queue = deque([start])
    while queue:
        node = queue.popleft()
        for neighbor in iter_neighbors(node, rows, cols):
            if maze[neighbor] == 0 and dist[neighbor] < 0:
                dist[neighbor] = dist[node] + 1
                queue.append(neighbor)
    return dist


def farthest_cell(dist):
    """Return the ``(row, col)`` of the maximum distance in ``dist``."""
    flat = int(np.argmax(dist))
    row, col = divmod(flat, dist.shape[1])
    return row, col


def count_components(maze):
    """Count 4-connected components of path cells (value 0)."""
    rows, cols = maze.shape
    seen = np.zeros((rows, cols), dtype=bool)
    count = 0
    for row in range(rows):
        for col in range(cols):
            if maze[row, col] == 0 and not seen[row, col]:
                count += 1
                seen[row, col] = True
                queue = deque([(row, col)])
                while queue:
                    node = queue.popleft()
                    for neighbor in iter_neighbors(node, rows, cols):
                        if maze[neighbor] == 0 and not seen[neighbor]:
                            seen[neighbor] = True
                            queue.append(neighbor)
    return count
