"""Shared grid helpers used by generators, solvers, validators and analysis code.

Coordinate convention: every coordinate is a ``[row, column]`` pair.
Maze matrices use ``0`` for open paths and ``1`` for walls.
"""

from collections import deque

import numpy as np

DIRECTIONS = ((-1, 0), (1, 0), (0, -1), (0, 1))


def cell_count(size):
    """Return the number of logical cells along one axis for a matrix of ``size``.

    Cells live at even matrix indices (0, 2, 4, ...), odd indices are passages
    or walls between neighbouring cells.
    """
    return (size + 1) // 2


def validate_size(size):
    """Validate a maze size and return it as a Python int.

    Raises:
        TypeError: if size is not an integer.
        ValueError: if size is smaller than 3.
    """
    if isinstance(size, (bool, np.bool_)) or not isinstance(size, (int, np.integer)):
        raise TypeError(f"size must be an integer, got {type(size).__name__}")
    if size < 3:
        raise ValueError(f"size must be >= 3, got {int(size)}")
    return int(size)


def parse_coordinate(point, name="point"):
    """Convert a ``[row, column]`` pair into a tuple of Python ints.

    Raises:
        ValueError: if point is None.
        TypeError: if point is not a 2-element sequence of integers.
    """
    if point is None:
        raise ValueError(f"{name} must not be None")
    if isinstance(point, np.ndarray):
        point = point.tolist()
    if not isinstance(point, (list, tuple)) or len(point) != 2:
        raise TypeError(f"{name} must be a [row, column] pair")
    row, col = point
    for value in (row, col):
        if isinstance(value, (bool, np.bool_)) or not isinstance(value, (int, np.integer)):
            raise TypeError(f"{name} coordinates must be integers, got {value!r}")
    return (int(row), int(col))


def coerce_maze(maze_matrix):
    """Convert input into a 2-D numeric numpy array.

    Raises:
        ValueError: if the matrix is None, empty, or not two-dimensional.
        TypeError: if the matrix cannot be converted or is non-numeric.
    """
    if maze_matrix is None:
        raise ValueError("maze matrix must not be None")
    try:
        arr = np.asarray(maze_matrix)
    except Exception as exc:  # noqa: BLE001 - convert any conversion failure
        raise TypeError(f"maze matrix cannot be converted to an array: {exc}") from exc
    if arr.size == 0:
        raise ValueError("maze matrix is empty")
    if arr.dtype.kind not in "biuf":
        raise TypeError(f"maze matrix must contain numeric values, got dtype {arr.dtype}")
    if arr.ndim != 2:
        raise ValueError(f"maze matrix must be two-dimensional, got {arr.ndim} dimension(s)")
    return arr


def check_in_bounds(arr, point, name):
    """Raise ValueError if ``point`` lies outside the matrix ``arr``."""
    height, width = arr.shape
    row, col = point
    if not (0 <= row < height and 0 <= col < width):
        raise ValueError(
            f"{name} {[row, col]} is out of bounds for maze of shape {height}x{width}"
        )


def prepare_search_inputs(maze_matrix, start_point, end_point):
    """Validate maze and endpoints for searching.

    Returns:
        (arr, start, end): numpy array, start tuple, end tuple.

    Raises:
        TypeError / ValueError with a descriptive message on invalid input.
    """
    arr = coerce_maze(maze_matrix)
    start = parse_coordinate(start_point, "start_point")
    end = parse_coordinate(end_point, "end_point")
    for point, name in ((start, "start_point"), (end, "end_point")):
        check_in_bounds(arr, point, name)
        if arr[point] != 0:
            raise ValueError(f"{name} {list(point)} is a wall (value {arr[point]})")
    return arr, start, end


def open_neighbors(mask, node):
    """Return the 4-connected open neighbours of ``node`` in boolean ``mask``."""
    height, width = mask.shape
    row, col = node
    result = []
    for d_row, d_col in DIRECTIONS:
        n_row = row + d_row
        n_col = col + d_col
        if 0 <= n_row < height and 0 <= n_col < width and mask[n_row, n_col]:
            result.append((n_row, n_col))
    return result


def bfs_distances(mask, start):
    """Return a dict mapping each reachable open node to its BFS distance from start."""
    dist = {start: 0}
    queue = deque([start])
    while queue:
        node = queue.popleft()
        for neighbour in open_neighbors(mask, node):
            if neighbour not in dist:
                dist[neighbour] = dist[node] + 1
                queue.append(neighbour)
    return dist


def farthest_cell(mask, start):
    """Return the open node farthest (in steps) from ``start``."""
    dist = bfs_distances(mask, start)
    return max(dist, key=dist.get)


def count_components(mask):
    """Count 4-connected components of open cells in boolean ``mask``."""
    height, width = mask.shape
    seen = np.zeros((height, width), dtype=bool)
    count = 0
    for row in range(height):
        for col in range(width):
            if mask[row, col] and not seen[row, col]:
                count += 1
                seen[row, col] = True
                stack = [(row, col)]
                while stack:
                    node = stack.pop()
                    for neighbour in open_neighbors(mask, node):
                        if not seen[neighbour]:
                            seen[neighbour] = True
                            stack.append(neighbour)
    return count


def reconstruct_path(parent, start, end):
    """Rebuild the start-to-end node sequence from a parent mapping."""
    path = [end]
    node = end
    while node != start:
        node = parent[node]
        path.append(node)
    path.reverse()
    return path


def build_result(found, nodes, explored, search_time):
    """Build the standard search result dictionary.

    ``path_length`` is the number of coordinates in the path (including start and end).
    """
    path = [[int(r), int(c)] for r, c in nodes] if found else []
    return {
        "found_solution": bool(found),
        "path": path,
        "explored_nodes_count": int(explored),
        "path_length": len(path),
        "search_time": float(search_time),
    }
