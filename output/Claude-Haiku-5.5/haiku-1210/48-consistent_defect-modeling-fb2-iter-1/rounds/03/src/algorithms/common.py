"""Shared helpers for maze generation and search algorithms."""

from collections import deque

import numpy as np

from config import DIRECTIONS, MIN_MAZE_SIZE, PATH_VALUE, WALL_VALUE


def to_point(value, name):
    """Convert a [row, column] pair into a list of Python ints."""
    if isinstance(value, np.ndarray):
        value = value.tolist()
    if not isinstance(value, (list, tuple)) or len(value) != 2:
        raise ValueError(f"{name} must be a [row, column] pair, got {value!r}")
    result = []
    for item in value:
        if isinstance(item, bool) or not isinstance(item, (int, np.integer)):
            raise ValueError(f"{name} must contain integer coordinates, got {value!r}")
        result.append(int(item))
    return result


def check_size(size):
    """Validate a (rows, columns) maze size and return it as a tuple."""
    rows, cols = to_point(size, "size")
    if rows <= 0 or cols <= 0:
        raise ValueError(f"maze size must be positive, got {[rows, cols]}")
    if rows < MIN_MAZE_SIZE or cols < MIN_MAZE_SIZE:
        raise ValueError(
            f"maze size must be at least {MIN_MAZE_SIZE}x{MIN_MAZE_SIZE}, got {[rows, cols]}"
        )
    return rows, cols


def check_point(point, rows, cols, name):
    """Validate a [row, column] point lies inside a rows x cols matrix."""
    r, c = to_point(point, name)
    if not (0 <= r < rows and 0 <= c < cols):
        raise ValueError(
            f"{name} {[r, c]} is out of bounds for a maze of shape {rows}x{cols}"
        )
    return [r, c]


def cell_grid(rows, cols):
    """Return the number of logical cells (n, m) that fit in a rows x cols matrix."""
    return (rows - 1) // 2, (cols - 1) // 2


def cell_to_matrix(i, j):
    """Map logical cell indices to matrix coordinates."""
    return 2 * i + 1, 2 * j + 1


def snap_to_cell(row, col, n, m):
    """Map a matrix coordinate to the logical cell that contains it."""
    return min(row // 2, n - 1), min(col // 2, m - 1)


def prepare_search(maze_matrix, start_point, end_point):
    """Validate search inputs and return (open_mask, start_tuple, end_tuple)."""
    if not isinstance(maze_matrix, np.ndarray):
        raise TypeError("maze_matrix must be a numpy.ndarray")
    if maze_matrix.ndim != 2:
        raise ValueError(f"maze_matrix must be 2-dimensional, got {maze_matrix.ndim} dimension(s)")
    if maze_matrix.size == 0:
        raise ValueError("maze_matrix is empty")
    dtype = maze_matrix.dtype
    if not (np.issubdtype(dtype, np.number) or dtype == np.bool_):
        raise TypeError(f"maze_matrix must have a numeric data type, got {dtype}")
    if not np.isin(maze_matrix, (PATH_VALUE, WALL_VALUE)).all():
        raise ValueError("maze_matrix may only contain the values 0 (path) and 1 (wall)")
    rows, cols = maze_matrix.shape
    start = check_point(start_point, rows, cols, "start_point")
    end = check_point(end_point, rows, cols, "end_point")
    open_mask = maze_matrix == PATH_VALUE
    if not open_mask[start[0], start[1]]:
        raise ValueError(f"start_point {start} is a wall")
    if not open_mask[end[0], end[1]]:
        raise ValueError(f"end_point {end} is a wall")
    return open_mask, (start[0], start[1]), (end[0], end[1])


def neighbors(open_mask, node):
    """Yield open orthogonal neighbours of a (row, col) node."""
    rows, cols = open_mask.shape
    r, c = node
    for dr, dc in DIRECTIONS:
        nr, nc = r + dr, c + dc
        if 0 <= nr < rows and 0 <= nc < cols and open_mask[nr, nc]:
            yield (nr, nc)


def build_path(parents, end):
    """Reconstruct the start-to-end node sequence from a parent map."""
    path = []
    node = end
    while node is not None:
        path.append(node)
        node = parents[node]
    path.reverse()
    return path


def path_to_lists(path):
    """Convert tuple path nodes into [row, column] lists."""
    return [[int(r), int(c)] for r, c in path]


def make_result(found, path, explored, elapsed):
    """Build the standard search result dictionary.

    The path is reported from end to start, as specified by the PRD data
    format (path[0] is the end point, path[-1] is the start point).
    """
    coords = path_to_lists(path)[::-1] if found else []
    return {
        "found_solution": bool(found),
        "path": coords,
        "explored_nodes_count": int(explored),
        "path_length": len(coords),
        "search_time": float(elapsed),
    }


def flood_fill(open_mask, start):
    """Return the set of nodes reachable from start through open cells."""
    seen = {start}
    queue = deque([start])
    while queue:
        node = queue.popleft()
        for nb in neighbors(open_mask, node):
            if nb not in seen:
                seen.add(nb)
                queue.append(nb)
    return seen


def count_components(open_mask):
    """Count connected components of open cells in a boolean mask."""
    seen = np.zeros(open_mask.shape, dtype=bool)
    count = 0
    for r, c in np.argwhere(open_mask):
        r, c = int(r), int(c)
        if seen[r, c]:
            continue
        count += 1
        seen[r, c] = True
        queue = deque([(r, c)])
        while queue:
            node = queue.popleft()
            for nb in neighbors(open_mask, node):
                if not seen[nb[0], nb[1]]:
                    seen[nb[0], nb[1]] = True
                    queue.append(nb)
    return count
