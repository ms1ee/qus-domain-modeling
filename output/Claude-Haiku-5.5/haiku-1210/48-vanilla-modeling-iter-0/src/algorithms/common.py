"""Shared helpers for maze generation, solving, validation and analysis.

Coordinate convention: every coordinate is a [row, column] pair.
Maze convention: 0 = open path, 1 = wall.
"""

from collections import deque

import numpy as np

DIRECTIONS = ((-1, 0), (1, 0), (0, -1), (0, 1))


def normalize_algorithm_name(algorithm, supported):
    """Return the canonical lower-case name of an algorithm.

    Raises:
        TypeError: if the algorithm is not a string.
        ValueError: if the algorithm is not supported.
    """
    if not isinstance(algorithm, str):
        raise TypeError("algorithm must be a string")
    name = algorithm.strip().lower()
    if name == "a*":
        name = "astar"
    if name not in supported:
        raise ValueError(
            f"unsupported algorithm '{algorithm}'; expected one of: {', '.join(supported)}"
        )
    return name


def validate_size(size):
    """Validate a maze size and return it as a Python int.

    Raises:
        TypeError: if size is not an integer.
        ValueError: if size is not positive.
    """
    if isinstance(size, bool) or not isinstance(size, (int, np.integer)):
        raise TypeError("size must be an integer")
    size = int(size)
    if size < 1:
        raise ValueError(f"size must be a positive integer, got {size}")
    return size


def end_point_for(size):
    """Return the default end point: the far corner cell of a generated maze."""
    last = size - 1 if size % 2 == 1 else size - 2
    return [last, last]


def coordinate_from_input(point, name="point"):
    """Convert a [row, column] input into a tuple of ints.

    Raises:
        TypeError: if the value is not a pair of integers.
        ValueError: if the value does not contain exactly two elements.
    """
    if point is None:
        raise TypeError(f"{name} must be a [row, column] pair, got None")
    if isinstance(point, (str, bytes, dict)):
        raise TypeError(f"{name} must be a [row, column] pair")
    try:
        items = list(point)
    except TypeError as exc:
        raise TypeError(f"{name} must be a [row, column] pair") from exc
    if len(items) != 2:
        raise ValueError(f"{name} must contain exactly two values [row, column], got {len(items)}")
    for value in items:
        if isinstance(value, bool) or not isinstance(value, (int, np.integer)):
            raise TypeError(f"{name} values must be integers, got {value!r}")
    return int(items[0]), int(items[1])


def snap_start_point(start_point, size):
    """Validate a generation start point and snap it onto a maze cell.

    Maze cells live at even row/column indices, so an odd coordinate is
    rounded down to the nearest cell.

    Raises:
        ValueError: if the point lies outside the maze.
    """
    if start_point is None:
        start_point = [0, 0]
    row, col = coordinate_from_input(start_point, "start_point")
    if not (0 <= row < size and 0 <= col < size):
        raise ValueError(
            f"start_point {[row, col]} is out of bounds for maze of size {size}"
        )
    return [row - row % 2, col - col % 2]


def ensure_maze_matrix(maze_matrix):
    """Validate a maze matrix and return a uint8 copy.

    Raises:
        ValueError: for None, empty, non-2D or non-0/1 matrices.
        TypeError: for non-ndarray or non-numeric matrices.
    """
    if maze_matrix is None:
        raise ValueError("maze_matrix must not be None")
    if not isinstance(maze_matrix, np.ndarray):
        raise TypeError(
            f"maze_matrix must be a numpy.ndarray, got {type(maze_matrix).__name__}"
        )
    if maze_matrix.size == 0:
        raise ValueError("maze_matrix is empty")
    if maze_matrix.ndim != 2:
        raise ValueError(
            f"maze_matrix must be 2-dimensional, got {maze_matrix.ndim} dimension(s)"
        )
    if not (maze_matrix.dtype == np.bool_ or np.issubdtype(maze_matrix.dtype, np.integer)):
        raise TypeError(
            f"maze_matrix must have a numeric integer dtype, got {maze_matrix.dtype}"
        )
    invalid = ~((maze_matrix == 0) | (maze_matrix == 1))
    if np.any(invalid):
        raise ValueError(
            f"maze_matrix contains {int(np.count_nonzero(invalid))} value(s) other than 0 and 1"
        )
    return maze_matrix.astype(np.uint8)


def check_in_bounds(coord, shape, name):
    """Raise ValueError if coord is outside a matrix of the given shape."""
    row, col = coord
    if not (0 <= row < shape[0] and 0 <= col < shape[1]):
        raise ValueError(
            f"{name} {list(coord)} is out of bounds for maze of shape {tuple(shape)}"
        )


def prepare_search(maze_matrix, start_point, end_point):
    """Validate search inputs and return (grid, start_tuple, end_tuple).

    Raises:
        ValueError / TypeError with a descriptive message on invalid input.
    """
    grid = ensure_maze_matrix(maze_matrix)
    start = coordinate_from_input(start_point, "start_point")
    end = coordinate_from_input(end_point, "end_point")
    check_in_bounds(start, grid.shape, "start_point")
    check_in_bounds(end, grid.shape, "end_point")
    if grid[start] != 0:
        raise ValueError(f"start_point {list(start)} is a wall")
    if grid[end] != 0:
        raise ValueError(f"end_point {list(end)} is a wall")
    return grid, start, end


def to_open_map(grid):
    """Return a list-of-lists boolean map where True marks an open path."""
    return (np.asarray(grid) == 0).tolist()


def open_neighbors(open_map, row, col):
    """Yield the open 4-neighbours of (row, col)."""
    rows = len(open_map)
    cols = len(open_map[0])
    for d_row, d_col in DIRECTIONS:
        n_row, n_col = row + d_row, col + d_col
        if 0 <= n_row < rows and 0 <= n_col < cols and open_map[n_row][n_col]:
            yield (n_row, n_col)


def flood_fill(open_map, start):
    """Return the set of open tiles reachable from start."""
    seen = {start}
    queue = deque([start])
    while queue:
        node = queue.popleft()
        for neighbour in open_neighbors(open_map, node[0], node[1]):
            if neighbour not in seen:
                seen.add(neighbour)
                queue.append(neighbour)
    return seen


def count_components(open_map):
    """Count the number of connected regions of open tiles."""
    visited = set()
    count = 0
    for r, row in enumerate(open_map):
        for c, is_open in enumerate(row):
            if is_open and (r, c) not in visited:
                count += 1
                visited.update(flood_fill(open_map, (r, c)))
    return count


def reconstruct_path(parent, end):
    """Rebuild a [row, column] list path from a parent map."""
    path = []
    node = end
    while node is not None:
        path.append([node[0], node[1]])
        node = parent[node]
    path.reverse()
    return path


def build_result(algorithm, found, path, explored, search_time):
    """Build the standard search result dictionary."""
    return {
        "algorithm": algorithm,
        "found_solution": bool(found),
        "path": path,
        "explored_nodes_count": int(explored),
        "path_length": len(path),
        "search_time": float(search_time),
    }
