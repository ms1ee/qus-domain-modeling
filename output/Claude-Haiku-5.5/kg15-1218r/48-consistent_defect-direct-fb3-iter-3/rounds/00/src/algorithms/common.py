"""Shared helpers for maze generation, solving, validation and analysis.

Conventions used across the project:
* Maze matrices are 2-D numpy arrays where 0 marks a path cell and 1 a wall.
* Coordinates use [row, column] order.
"""

import operator
from collections import deque

import numpy as np

PATH_VALUE = 0
WALL_VALUE = 1
DIRECTIONS = ((-1, 0), (1, 0), (0, -1), (0, 1))


def to_point(value, name="point"):
    """Convert a [row, column] value into a tuple of Python ints.

    Raises ValueError for malformed or non-integer coordinates.
    """
    if isinstance(value, np.ndarray):
        value = value.tolist()
    if not isinstance(value, (list, tuple)) or len(value) != 2:
        raise ValueError(f"{name} must be a [row, column] pair, got {value!r}")
    try:
        return (operator.index(value[0]), operator.index(value[1]))
    except TypeError:
        raise ValueError(f"{name} coordinates must be integers, got {value!r}") from None


def point_to_list(point):
    """Return a [row, column] list of Python ints."""
    return [int(point[0]), int(point[1])]


def path_to_list(path):
    """Convert a sequence of (row, column) tuples into a list of [row, column] lists."""
    return [[int(node[0]), int(node[1])] for node in path]


def _as_int(value, label):
    if isinstance(value, bool):
        raise ValueError(f"maze {label} must be an integer, got {value!r}")
    try:
        return operator.index(value)
    except TypeError:
        raise ValueError(f"maze {label} must be an integer, got {value!r}") from None


def normalize_size(size):
    """Return (rows, cols) for an integer size or a (rows, cols) pair.

    Raises ValueError for non-integer or non-positive sizes.
    """
    if isinstance(size, np.ndarray):
        size = size.tolist()
    if isinstance(size, (list, tuple)):
        if len(size) != 2:
            raise ValueError("size must be an integer or a (rows, cols) pair")
        rows = _as_int(size[0], "rows")
        cols = _as_int(size[1], "cols")
    else:
        rows = cols = _as_int(size, "size")
    if rows <= 0 or cols <= 0:
        raise ValueError(f"maze size must be positive, got {rows}x{cols}")
    return rows, cols


def open_mask(maze_matrix):
    """Return a nested list of booleans where True marks a path cell (value 0)."""
    return (np.asarray(maze_matrix) == PATH_VALUE).tolist()


def open_neighbors(grid, node):
    """Yield the 4-connected open neighbours of node in a boolean grid."""
    r, c = node
    rows = len(grid)
    cols = len(grid[0])
    for dr, dc in DIRECTIONS:
        nr, nc = r + dr, c + dc
        if 0 <= nr < rows and 0 <= nc < cols and grid[nr][nc]:
            yield (nr, nc)


def is_reachable(grid, start, end):
    """Return True if end can be reached from start through open cells."""
    if start == end:
        return True
    seen = {start}
    queue = deque([start])
    while queue:
        node = queue.popleft()
        for nb in open_neighbors(grid, node):
            if nb == end:
                return True
            if nb not in seen:
                seen.add(nb)
                queue.append(nb)
    return False


def count_components(grid):
    """Count 4-connected components of open cells in a boolean grid."""
    rows = len(grid)
    cols = len(grid[0]) if rows else 0
    seen = [[False] * cols for _ in range(rows)]
    components = 0
    for r in range(rows):
        for c in range(cols):
            if grid[r][c] and not seen[r][c]:
                components += 1
                seen[r][c] = True
                stack = [(r, c)]
                while stack:
                    node = stack.pop()
                    for nb in open_neighbors(grid, node):
                        if not seen[nb[0]][nb[1]]:
                            seen[nb[0]][nb[1]] = True
                            stack.append(nb)
    return components


def build_path(parents, end):
    """Rebuild a path from parent links. Returned list runs from end back to start."""
    path = [end]
    while parents.get(path[-1]) is not None:
        path.append(parents[path[-1]])
    return path
