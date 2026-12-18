"""Shared grid helpers used by generators, solvers, validators and analysis.

Coordinates are always [row, column]. Internally tuples (row, column) of
Python ints are used.
"""

from collections import deque

import numpy as np

from config import NEIGHBOR_OFFSETS, PATH_VALUE


def to_point(value, name="point"):
    """Convert a [row, column] value into a tuple of Python ints.

    Raises ValueError with a descriptive message on invalid input.
    """
    if value is None:
        raise ValueError(f"{name} must not be None")
    if isinstance(value, (str, bytes, dict)):
        raise ValueError(f"{name} must be a [row, column] pair")
    try:
        items = list(value)
    except TypeError as exc:
        raise ValueError(f"{name} must be a [row, column] pair") from exc
    if len(items) != 2:
        raise ValueError(f"{name} must contain exactly two coordinates [row, column]")
    result = []
    for item in items:
        if isinstance(item, (bool, np.bool_)) or not isinstance(item, (int, np.integer)):
            raise ValueError(
                f"{name} coordinates must be integers, got {type(item).__name__}"
            )
        result.append(int(item))
    return (result[0], result[1])


def cell_dims(rows, cols):
    """Return the number of logical cells per axis for a grid of rows x cols."""
    return (rows - 1) // 2, (cols - 1) // 2


def cell_to_grid(cell):
    """Map a logical cell index (i, j) to its grid position (2i+1, 2j+1)."""
    return (2 * cell[0] + 1, 2 * cell[1] + 1)


def snap_to_cell(rows, cols, point):
    """Map a grid point to the nearest valid logical cell index."""
    cell_rows, cell_cols = cell_dims(rows, cols)
    ci = min(max(point[0] // 2, 0), cell_rows - 1)
    cj = min(max(point[1] // 2, 0), cell_cols - 1)
    return (int(ci), int(cj))


def in_bounds(maze, point):
    """Return True when point lies inside the maze array."""
    return 0 <= point[0] < maze.shape[0] and 0 <= point[1] < maze.shape[1]


def neighbors(maze, point):
    """Yield the open orthogonal neighbours of point."""
    row, col = point
    rows, cols = maze.shape
    for d_row, d_col in NEIGHBOR_OFFSETS:
        n_row = row + d_row
        n_col = col + d_col
        if 0 <= n_row < rows and 0 <= n_col < cols and maze[n_row, n_col] == PATH_VALUE:
            yield (n_row, n_col)


def bfs_distances(maze, start):
    """Breadth-first distances (in steps) from start over open cells.

    Returns (distance_dict, farthest_node).
    """
    distances = {start: 0}
    queue = deque([start])
    last = start
    while queue:
        node = queue.popleft()
        last = node
        for nxt in neighbors(maze, node):
            if nxt not in distances:
                distances[nxt] = distances[node] + 1
                queue.append(nxt)
    return distances, last


def farthest_open_cell(maze, start):
    """Return the open cell farthest (by BFS distance) from start."""
    _, last = bfs_distances(maze, start)
    return (int(last[0]), int(last[1]))


def count_components(maze):
    """Count connected regions of open cells."""
    rows, cols = maze.shape
    seen = np.zeros((rows, cols), dtype=bool)
    count = 0
    for row in range(rows):
        for col in range(cols):
            if maze[row, col] == PATH_VALUE and not seen[row, col]:
                count += 1
                seen[row, col] = True
                stack = [(row, col)]
                while stack:
                    node = stack.pop()
                    for nxt in neighbors(maze, node):
                        if not seen[nxt]:
                            seen[nxt] = True
                            stack.append(nxt)
    return count


def reconstruct_path(parents, end):
    """Rebuild a path [[r, c], ...] from a parent dictionary (start maps to None)."""
    path = [end]
    node = end
    while parents[node] is not None:
        node = parents[node]
        path.append(node)
    path.reverse()
    return [[int(r), int(c)] for r, c in path]
