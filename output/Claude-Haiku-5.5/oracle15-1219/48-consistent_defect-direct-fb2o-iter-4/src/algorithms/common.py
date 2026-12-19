"""Shared helpers for maze generation, validation and search.

Conventions used across the project:
    * Maze matrices are 2-D integer arrays; 1 is a path cell, 0 is a wall.
    * Coordinates are [row, column] pairs.
    * Paths are lists of [row, column] coordinates ordered from start to end.
    * Path length is the number of cells on the path, including start and end.
"""

from collections import deque

import numpy as np

import config

# Step between two neighbouring cells of a maze built on odd/even cell grids.
CELL_STEPS = ((-2, 0), (2, 0), (0, -2), (0, 2))
# Step between two directly adjacent map positions.
NEIGHBOR_STEPS = ((-1, 0), (1, 0), (0, -1), (0, 1))

OPEN_VALUE = config.PATH_VALUE
WALL_VALUE = config.WALL_VALUE


def normalize_size(size):
    """Return (rows, cols) from an int or a 2-element sequence."""
    if isinstance(size, bool):
        raise TypeError("size must be an integer or a sequence of two integers")
    if isinstance(size, (int, np.integer)):
        rows = cols = int(size)
    else:
        try:
            values = list(size)
        except TypeError as exc:
            raise TypeError("size must be an integer or a sequence of two integers") from exc
        if len(values) != 2:
            raise ValueError(f"size must contain exactly two dimensions, got {len(values)}")
        for value in values:
            if isinstance(value, bool) or not isinstance(value, (int, np.integer)):
                raise TypeError(f"size dimensions must be integers, got {value!r}")
        rows, cols = int(values[0]), int(values[1])
    if rows <= 0 or cols <= 0:
        raise ValueError(f"size must be positive, got ({rows}, {cols})")
    return rows, cols


def normalize_point(point, name="point"):
    """Convert a coordinate-like object into a tuple (row, col) of ints."""
    if point is None:
        raise ValueError(f"{name} must not be None")
    if isinstance(point, (str, bytes, dict)):
        raise TypeError(f"{name} must be a sequence of two integers, got {type(point).__name__}")
    try:
        values = list(point)
    except TypeError as exc:
        raise TypeError(f"{name} must be a sequence of two integers, got {type(point).__name__}") from exc
    if len(values) != 2:
        raise ValueError(f"{name} must contain exactly two coordinates, got {len(values)}")
    result = []
    for value in values:
        if isinstance(value, (bool, np.bool_)) or not isinstance(value, (int, np.integer)):
            raise TypeError(f"{name} coordinates must be integers, got {value!r}")
        result.append(int(value))
    return (result[0], result[1])


def check_in_bounds(point, shape, name="point"):
    """Raise ValueError if point is outside a maze of the given shape."""
    row, col = point
    if not (0 <= row < shape[0] and 0 <= col < shape[1]):
        raise ValueError(
            f"{name} {list(point)} is out of bounds for maze of shape {tuple(shape)}"
        )


def coerce_maze_matrix(maze_matrix):
    """Validate that maze_matrix is a non-empty 2-D integer matrix of 0/1 values.

    Returns the matrix as a numpy.ndarray. Raises TypeError or ValueError with a
    descriptive message when the input is invalid.
    """
    if maze_matrix is None:
        raise ValueError("maze_matrix must not be None")
    if isinstance(maze_matrix, np.ndarray):
        array = maze_matrix
    elif isinstance(maze_matrix, list):
        try:
            array = np.asarray(maze_matrix)
        except (ValueError, TypeError) as exc:
            raise TypeError(f"maze_matrix list is malformed: {exc}") from exc
    else:
        raise TypeError(
            f"maze_matrix must be a numpy.ndarray or list, got {type(maze_matrix).__name__}"
        )
    if array.size == 0:
        raise ValueError("maze_matrix is empty")
    if array.ndim != 2:
        raise ValueError(f"maze_matrix must be 2-dimensional, got {array.ndim} dimensions")
    if not np.issubdtype(array.dtype, np.integer):
        raise TypeError(f"maze_matrix must have an integer dtype, got {array.dtype}")
    if np.any((array != OPEN_VALUE) & (array != WALL_VALUE)):
        raise ValueError("maze_matrix may only contain 1 (path) and 0 (wall)")
    return array


def prepare_search(maze_matrix, start_point, end_point):
    """Validate maze and endpoints; return (maze, start, end) as tuples."""
    maze = coerce_maze_matrix(maze_matrix)
    start = normalize_point(start_point, "start_point")
    end = normalize_point(end_point, "end_point")
    check_in_bounds(start, maze.shape, "start_point")
    check_in_bounds(end, maze.shape, "end_point")
    if maze[start] != OPEN_VALUE:
        raise ValueError(f"start_point {list(start)} is a wall (value {WALL_VALUE})")
    if maze[end] != OPEN_VALUE:
        raise ValueError(f"end_point {list(end)} is a wall (value {WALL_VALUE})")
    return maze, start, end


def iter_open_neighbors(maze, row, col):
    """Yield in-bounds 4-neighbours of (row, col) that are open path cells."""
    rows, cols = maze.shape
    for d_row, d_col in NEIGHBOR_STEPS:
        n_row, n_col = row + d_row, col + d_col
        if 0 <= n_row < rows and 0 <= n_col < cols and maze[n_row, n_col] == OPEN_VALUE:
            yield (n_row, n_col)


def reconstruct_path(parent, end):
    """Rebuild a start-to-end path from a parent map."""
    path = []
    node = end
    while node is not None:
        path.append(node)
        node = parent[node]
    path.reverse()
    return path


def to_coordinate_list(nodes):
    """Convert an iterable of (row, col) into a list of [row, col] ints."""
    return [[int(row), int(col)] for row, col in nodes]


def farthest_open_cell(maze, start):
    """Return the open cell reachable from start that is farthest in BFS distance."""
    distance = {start: 0}
    queue = deque([start])
    last = start
    while queue:
        node = queue.popleft()
        last = node
        for neighbor in iter_open_neighbors(maze, node[0], node[1]):
            if neighbor not in distance:
                distance[neighbor] = distance[node] + 1
                queue.append(neighbor)
    return last


def count_components(maze):
    """Count connected components of open cells in a maze."""
    rows, cols = maze.shape
    seen = np.zeros((rows, cols), dtype=bool)
    components = 0
    for row in range(rows):
        for col in range(cols):
            if maze[row, col] == OPEN_VALUE and not seen[row, col]:
                components += 1
                seen[row, col] = True
                queue = deque([(row, col)])
                while queue:
                    node = queue.popleft()
                    for neighbor in iter_open_neighbors(maze, node[0], node[1]):
                        if not seen[neighbor]:
                            seen[neighbor] = True
                            queue.append(neighbor)
    return components
