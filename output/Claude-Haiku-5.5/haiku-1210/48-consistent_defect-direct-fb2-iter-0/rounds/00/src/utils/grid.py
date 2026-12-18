"""Shared grid helpers used by generators, solvers, validators and analysis code.

Coordinate convention: every coordinate is a [row, column] pair.
Cell convention: 0 = passage (path), 1 = wall.
"""

from collections import deque

import numpy as np

from config import PATH_VALUE

NEIGHBOR_OFFSETS = ((-1, 0), (1, 0), (0, -1), (0, 1))


def normalize_point(point, name="point"):
    """Convert a [row, col] list/tuple/ndarray into a tuple of Python ints.

    Raises ValueError with a descriptive message on invalid input.
    """
    if isinstance(point, np.ndarray):
        values = point.tolist()
    elif isinstance(point, (list, tuple)):
        values = list(point)
    else:
        raise ValueError(
            f"{name} must be a list, tuple or numpy array of two integers, "
            f"got {type(point).__name__}"
        )
    if len(values) != 2:
        raise ValueError(
            f"{name} must contain exactly two coordinates [row, col], got {len(values)}"
        )
    result = []
    for value in values:
        if isinstance(value, bool) or not isinstance(value, (int, np.integer)):
            raise ValueError(f"{name} coordinates must be integers, got {value!r}")
        result.append(int(value))
    return (result[0], result[1])


def in_bounds(shape, point):
    """Return True when point lies inside a matrix of the given shape."""
    row, col = point
    return 0 <= row < shape[0] and 0 <= col < shape[1]


def neighbors(maze, node):
    """Yield the in-bounds passage neighbours of node."""
    rows, cols = maze.shape
    row, col = node
    for d_row, d_col in NEIGHBOR_OFFSETS:
        n_row, n_col = row + d_row, col + d_col
        if 0 <= n_row < rows and 0 <= n_col < cols and maze[n_row, n_col] == PATH_VALUE:
            yield (n_row, n_col)


def reconstruct_path(parent, end):
    """Rebuild a start->end path from a parent dictionary."""
    path = []
    node = end
    while node is not None:
        path.append(node)
        node = parent[node]
    path.reverse()
    return path


def make_result(found, path, visit_order, explored, elapsed):
    """Build the standard solver result dictionary."""
    return {
        "found_solution": bool(found),
        "path": [[int(r), int(c)] for r, c in path],
        "visit_order": [[int(r), int(c)] for r, c in visit_order],
        "explored_nodes_count": int(explored),
        "path_length": len(path),
        "search_time": float(elapsed),
    }


def is_reachable(maze, start, end):
    """Return True if end can be reached from start through passage cells."""
    if start == end:
        return True
    seen = {start}
    queue = deque([start])
    while queue:
        node = queue.popleft()
        if node == end:
            return True
        for nb in neighbors(maze, node):
            if nb not in seen:
                seen.add(nb)
                queue.append(nb)
    return False


def count_components(maze):
    """Count connected components formed by passage cells."""
    rows, cols = maze.shape
    seen = np.zeros((rows, cols), dtype=bool)
    count = 0
    for row, col in np.argwhere(maze == PATH_VALUE):
        row, col = int(row), int(col)
        if seen[row, col]:
            continue
        count += 1
        seen[row, col] = True
        stack = [(row, col)]
        while stack:
            c_row, c_col = stack.pop()
            for d_row, d_col in NEIGHBOR_OFFSETS:
                n_row, n_col = c_row + d_row, c_col + d_col
                if (
                    0 <= n_row < rows
                    and 0 <= n_col < cols
                    and not seen[n_row, n_col]
                    and maze[n_row, n_col] == PATH_VALUE
                ):
                    seen[n_row, n_col] = True
                    stack.append((n_row, n_col))
    return count


def lattice_end_point(rows, cols, start):
    """Return the bottom-right lattice cell that shares start's row/column parity."""
    p_row, p_col = start[0] % 2, start[1] % 2
    end_row = rows - 1 if (rows - 1) % 2 == p_row else rows - 2
    end_col = cols - 1 if (cols - 1) % 2 == p_col else cols - 2
    return (end_row, end_col)
