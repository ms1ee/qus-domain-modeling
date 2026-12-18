"""Shared helpers used by the maze generators, solvers and validators."""

import heapq  # noqa: F401  (kept for submodules that import from here)
from collections import deque

import numpy as np

from config import DIRECTIONS


def _as_int(value, name):
    """Return ``value`` as a Python int, rejecting non-integers and bools."""
    if isinstance(value, bool) or not isinstance(value, (int, np.integer)):
        raise TypeError(f"{name} must be an integer, got {type(value).__name__}")
    return int(value)


def normalize_size(size):
    """Convert a size argument into an odd-by-odd matrix shape ``(rows, cols)``.

    ``size`` may be an integer (square maze) or a ``(rows, cols)`` pair.
    Even dimensions are increased by one so that every maze has a border
    cell on both ends of each axis.
    """
    if isinstance(size, (list, tuple, np.ndarray)):
        if len(size) != 2:
            raise TypeError("size must be an integer or a (rows, cols) pair")
        rows = _as_int(size[0], "size rows")
        cols = _as_int(size[1], "size cols")
    else:
        rows = cols = _as_int(size, "size")
    if rows < 1 or cols < 1:
        raise ValueError(f"maze size must be positive, got ({rows}, {cols})")
    if rows % 2 == 0:
        rows += 1
    if cols % 2 == 0:
        cols += 1
    return rows, cols


def normalize_point(point, shape, name="start_point"):
    """Validate a ``[row, column]`` coordinate against a matrix shape."""
    if not isinstance(point, (list, tuple, np.ndarray)) or len(point) != 2:
        raise TypeError(f"{name} must be a [row, column] pair")
    row = _as_int(point[0], f"{name} row")
    col = _as_int(point[1], f"{name} column")
    rows, cols = shape
    if not (0 <= row < rows and 0 <= col < cols):
        raise ValueError(
            f"{name} [{row}, {col}] is out of bounds for maze of shape ({rows}, {cols})"
        )
    return row, col


def check_maze_array(maze):
    """Raise ``TypeError``/``ValueError`` if ``maze`` cannot be searched."""
    if not isinstance(maze, np.ndarray):
        raise TypeError(f"maze matrix must be a numpy.ndarray, got {type(maze).__name__}")
    if maze.size == 0:
        raise ValueError("maze matrix is empty")
    if maze.ndim != 2:
        raise ValueError(f"maze matrix must be 2-dimensional, got {maze.ndim} dimensions")
    if not (np.issubdtype(maze.dtype, np.number) or maze.dtype == np.bool_):
        raise TypeError(f"maze matrix must have a numeric dtype, got {maze.dtype}")
    if not np.isin(maze, (0, 1)).all():
        raise ValueError("maze matrix contains values other than 0 and 1")


def check_search_inputs(maze, start_point, end_point):
    """Validate a maze and search endpoints; return normalized start/end tuples."""
    check_maze_array(maze)
    start = normalize_point(start_point, maze.shape, "start_point")
    end = normalize_point(end_point, maze.shape, "end_point")
    if maze[start] != 0:
        raise ValueError(f"start_point {list(start)} is a wall, not a path cell")
    if maze[end] != 0:
        raise ValueError(f"end_point {list(end)} is a wall, not a path cell")
    return start, end


def cell_grid_shape(shape):
    """Return the number of logical cells ``(cell_rows, cell_cols)`` for a matrix shape."""
    rows, cols = shape
    return (rows + 1) // 2, (cols + 1) // 2


def open_neighbors(maze, node):
    """Yield in-bounds open (value 0) four-neighbours of ``node``."""
    row, col = node
    rows, cols = maze.shape
    for d_row, d_col in DIRECTIONS:
        n_row, n_col = row + d_row, col + d_col
        if 0 <= n_row < rows and 0 <= n_col < cols and maze[n_row, n_col] == 0:
            yield (n_row, n_col)


def reachable_cells(maze, start):
    """Return the set of open cells reachable from ``start`` (BFS)."""
    seen = {start}
    queue = deque([start])
    while queue:
        current = queue.popleft()
        for neighbor in open_neighbors(maze, current):
            if neighbor not in seen:
                seen.add(neighbor)
                queue.append(neighbor)
    return seen


def count_open_regions(maze):
    """Count the connected components formed by open cells."""
    rows, cols = maze.shape
    seen = np.zeros(maze.shape, dtype=bool)
    regions = 0
    for row in range(rows):
        for col in range(cols):
            if maze[row, col] == 0 and not seen[row, col]:
                regions += 1
                seen[row, col] = True
                queue = deque([(row, col)])
                while queue:
                    current = queue.popleft()
                    for neighbor in open_neighbors(maze, current):
                        if not seen[neighbor]:
                            seen[neighbor] = True
                            queue.append(neighbor)
    return regions


def manhattan(a, b):
    """Manhattan distance between two ``(row, col)`` tuples."""
    return abs(a[0] - b[0]) + abs(a[1] - b[1])


def reconstruct_path(parent, end):
    """Rebuild the start-to-end path from a parent mapping (start maps to None)."""
    path = []
    node = end
    while node is not None:
        path.append(node)
        node = parent[node]
    path.reverse()
    return path


def make_result(algorithm, found, path, explored, elapsed):
    """Build the standard solver result dictionary."""
    path_list = [[int(r), int(c)] for r, c in path] if found else []
    return {
        "success": True,
        "error": None,
        "algorithm": algorithm,
        "found_solution": bool(found),
        "path": path_list,
        "explored_nodes_count": int(explored),
        "path_length": len(path_list),
        "search_time": float(elapsed),
    }
