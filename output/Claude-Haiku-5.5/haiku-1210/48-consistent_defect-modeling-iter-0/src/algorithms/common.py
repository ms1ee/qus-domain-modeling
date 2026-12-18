"""Shared helpers and result type for generators and pathfinding algorithms."""

from collections import deque
from dataclasses import dataclass, field

import numpy as np

from config import PATH_VALUE, DIRECTIONS


@dataclass
class PathResult:
    """Outcome of a single pathfinding run.

    path: coordinates [row, column] from end to start (empty if not found).
    nodes_explored: number of nodes taken off the frontier during search.
    search_time: wall-clock seconds spent searching.
    path_length: number of cells in ``path``.
    found: whether a path between the endpoints exists.
    visited_order: coordinates in the order they were visited.
    """

    path: list = field(default_factory=list)
    nodes_explored: int = 0
    search_time: float = 0.0
    path_length: int = 0
    found: bool = False
    visited_order: list = field(default_factory=list)


def check_maze_matrix(maze_matrix):
    """Raise TypeError/ValueError if the matrix is unusable for searching."""
    if not isinstance(maze_matrix, np.ndarray):
        raise TypeError(
            "maze_matrix must be a numpy.ndarray, got %s" % type(maze_matrix).__name__
        )
    if maze_matrix.size == 0:
        raise ValueError("maze_matrix is empty")
    if maze_matrix.ndim != 2:
        raise ValueError(
            "maze_matrix must be 2-dimensional, got %d dimensions" % maze_matrix.ndim
        )
    if not np.issubdtype(maze_matrix.dtype, np.number):
        raise TypeError(
            "maze_matrix must contain numeric values, got dtype %s" % maze_matrix.dtype
        )


def parse_point(point, name, shape=None):
    """Convert a [row, column] pair into a tuple of Python ints.

    Raises TypeError for wrong types and ValueError for wrong length or
    out-of-bounds coordinates (when ``shape`` is given).
    """
    if point is None or isinstance(point, (str, bytes, dict)):
        raise TypeError("%s must be a coordinate pair [row, column]" % name)
    try:
        seq = list(point)
    except TypeError as exc:
        raise TypeError("%s must be a coordinate pair [row, column]" % name) from exc
    if len(seq) != 2:
        raise ValueError(
            "%s must contain exactly two values [row, column], got %d" % (name, len(seq))
        )
    coords = []
    for value in seq:
        if isinstance(value, (bool, np.bool_)) or not isinstance(value, (int, np.integer)):
            raise TypeError("%s coordinates must be integers, got %r" % (name, value))
        coords.append(int(value))
    row, col = coords
    if shape is not None and not (0 <= row < shape[0] and 0 <= col < shape[1]):
        raise ValueError(
            "%s %s is out of bounds for maze of shape %s" % (name, [row, col], tuple(shape))
        )
    return row, col


def check_open(maze_matrix, point, name):
    """Raise ValueError if the point lies on a wall."""
    if maze_matrix[point[0], point[1]] != PATH_VALUE:
        raise ValueError("%s %s lies on a wall" % (name, list(point)))


def open_neighbors(maze_matrix, node):
    """Return open 4-neighbours of ``node`` as tuples, in DIRECTIONS order."""
    rows, cols = maze_matrix.shape
    row, col = node
    result = []
    for d_row, d_col in DIRECTIONS:
        n_row, n_col = row + d_row, col + d_col
        if 0 <= n_row < rows and 0 <= n_col < cols and maze_matrix[n_row, n_col] == PATH_VALUE:
            result.append((n_row, n_col))
    return result


def reconstruct_path(parents, start, end):
    """Follow parent links from end back to start.

    Returns a list of [row, column] lists ordered from end to start.
    """
    path = []
    node = end
    while node is not None:
        path.append([node[0], node[1]])
        node = parents.get(node)
    return path


def bfs_farthest(maze_matrix, start):
    """Return the open cell farthest (in steps) from ``start`` and the distance map."""
    distances = {start: 0}
    queue = deque([start])
    farthest = start
    while queue:
        node = queue.popleft()
        if distances[node] > distances[farthest]:
            farthest = node
        for neighbour in open_neighbors(maze_matrix, node):
            if neighbour not in distances:
                distances[neighbour] = distances[node] + 1
                queue.append(neighbour)
    return farthest, distances


def count_open_components(maze_matrix):
    """Count connected regions formed by open cells."""
    open_mask = maze_matrix == PATH_VALUE
    seen = np.zeros(open_mask.shape, dtype=bool)
    components = 0
    for row, col in np.argwhere(open_mask):
        if seen[row, col]:
            continue
        components += 1
        seen[row, col] = True
        stack = [(int(row), int(col))]
        while stack:
            node = stack.pop()
            for neighbour in open_neighbors(maze_matrix, node):
                if not seen[neighbour]:
                    seen[neighbour] = True
                    stack.append(neighbour)
    return components
