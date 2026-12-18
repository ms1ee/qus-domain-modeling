"""Shared helper functions for the maze generation and solving project.

Coordinates everywhere in the project use the [row, column] convention.
Internally, points are represented as tuples of Python ints.
"""

from collections import deque

import numpy as np

# Four-connected moves: up, down, left, right.
DIRECTIONS = ((-1, 0), (1, 0), (0, -1), (0, 1))


def normalize_point(point, name="point"):
    """Convert a [row, col] coordinate into a tuple of Python ints.

    Raises ValueError with a descriptive message for malformed input.
    """
    if isinstance(point, np.ndarray):
        point = point.tolist()
    if not isinstance(point, (list, tuple)) or len(point) != 2:
        raise ValueError(f"{name} must be a [row, col] pair, got {point!r}")
    coords = []
    for value in point:
        if isinstance(value, bool) or not isinstance(value, (int, np.integer)):
            raise ValueError(f"{name} coordinates must be integers, got {point!r}")
        coords.append(int(value))
    return (coords[0], coords[1])


def point_to_list(point):
    """Return a [row, col] list of Python ints for a coordinate."""
    return [int(point[0]), int(point[1])]


def in_bounds(shape, point):
    """Return True if point lies inside a matrix of the given shape."""
    return 0 <= point[0] < shape[0] and 0 <= point[1] < shape[1]


def neighbors(shape, point):
    """Return the in-bounds four-connected neighbours of a point."""
    row, col = point
    result = []
    for d_row, d_col in DIRECTIONS:
        n_row, n_col = row + d_row, col + d_col
        if 0 <= n_row < shape[0] and 0 <= n_col < shape[1]:
            result.append((n_row, n_col))
    return result


def check_maze_format(maze_matrix):
    """Check the structural validity of a maze matrix.

    Returns a list of human readable error strings (empty if valid).
    """
    if maze_matrix is None:
        return ["maze_matrix is None"]
    if not isinstance(maze_matrix, np.ndarray):
        return [f"maze_matrix must be a numpy.ndarray, got {type(maze_matrix).__name__}"]
    if maze_matrix.size == 0:
        return ["maze_matrix is empty"]
    if maze_matrix.ndim != 2:
        return [f"maze_matrix must be 2-dimensional, got shape {maze_matrix.shape}"]
    if maze_matrix.dtype != np.bool_ and not np.issubdtype(maze_matrix.dtype, np.integer):
        return [
            f"maze_matrix has incorrect data type {maze_matrix.dtype}; "
            "expected an integer type (uint8 is standard)"
        ]
    invalid = np.unique(maze_matrix[(maze_matrix != 0) & (maze_matrix != 1)])
    if invalid.size:
        return [f"maze_matrix contains values other than 0 and 1: {invalid[:5].tolist()}"]
    return []


def prepare_search(maze_matrix, start_point, end_point):
    """Validate search inputs and return (maze, start_tuple, end_tuple).

    Raises ValueError with a meaningful message when inputs are invalid.
    """
    errors = check_maze_format(maze_matrix)
    if errors:
        raise ValueError("; ".join(errors))
    start = normalize_point(start_point, "start_point")
    end = normalize_point(end_point, "end_point")
    for name, point in (("start_point", start), ("end_point", end)):
        if not in_bounds(maze_matrix.shape, point):
            raise ValueError(
                f"{name} {point_to_list(point)} is out of bounds for maze shape {maze_matrix.shape}"
            )
        if maze_matrix[point] != 0:
            raise ValueError(f"{name} {point_to_list(point)} is a wall (value 1)")
    return maze_matrix, start, end


def make_result(found, path, explored, search_time, error=None):
    """Build the standard pathfinding result dictionary."""
    return {
        "found_solution": bool(found),
        "path": path,
        "explored_nodes_count": int(explored),
        "path_length": len(path),
        "search_time": float(search_time),
        "error": error,
        "algorithm": None,
    }


def reconstruct_path(parent, end):
    """Rebuild a [row, col] path list from a parent map ending at `end`."""
    path = []
    node = end
    while node is not None:
        path.append(point_to_list(node))
        node = parent[node]
    path.reverse()
    return path


def bfs_distances(maze_matrix, start):
    """Return a dict mapping every open cell reachable from start to its distance."""
    distances = {start: 0}
    queue = deque([start])
    while queue:
        node = queue.popleft()
        for nb in neighbors(maze_matrix.shape, node):
            if nb not in distances and maze_matrix[nb] == 0:
                distances[nb] = distances[node] + 1
                queue.append(nb)
    return distances


def grid_cells(height, width):
    """Number of logical cells (nodes) along each axis for a matrix of given size.

    Cell (i, j) lives at matrix position (2i, 2j); odd positions are walls or passages.
    """
    return (height + 1) // 2, (width + 1) // 2


def node_index(point, height, width):
    """Map a matrix coordinate (in bounds) to the logical cell index that contains it."""
    cells_r, cells_c = grid_cells(height, width)
    i = min(point[0] // 2, cells_r - 1)
    j = min(point[1] // 2, cells_c - 1)
    return int(i), int(j)
