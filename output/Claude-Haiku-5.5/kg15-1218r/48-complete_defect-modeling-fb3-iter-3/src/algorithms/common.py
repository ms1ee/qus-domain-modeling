"""Shared helpers for maze generation, validation and solving.

Coordinate convention: every coordinate is a [row, column] pair.
Maze convention: 0 = open cell, 1 = wall.
"""
from collections import deque

import numpy as np

DIRECTIONS = ((-1, 0), (1, 0), (0, -1), (0, 1))
MIN_MAZE_DIMENSION = 3


def to_maze_array(maze_matrix):
    """Convert input into a validated uint8 maze matrix.

    Raises:
        ValueError: If the matrix is None, empty, not 2-D, non-numeric,
            or contains values other than 0 and 1.
    """
    if maze_matrix is None:
        raise ValueError("maze_matrix must not be None")
    try:
        arr = np.asarray(maze_matrix)
    except (ValueError, TypeError) as exc:
        raise ValueError(f"maze_matrix cannot be converted to a numpy array: {exc}") from exc
    if arr.size == 0:
        raise ValueError("maze_matrix is empty")
    if arr.ndim != 2:
        raise ValueError(f"maze_matrix must be 2-dimensional, got {arr.ndim} dimension(s)")
    if arr.dtype.kind not in "biuf":
        raise ValueError(f"maze_matrix must contain numeric values, got dtype {arr.dtype}")
    if not np.all(np.isin(arr, [0, 1])):
        raise ValueError("maze_matrix values must be only 0 (open) or 1 (wall)")
    return arr.astype(np.uint8)


def to_point(point, shape, name="point"):
    """Validate a [row, column] coordinate against a matrix shape.

    Returns:
        A tuple (row, column) of Python ints.

    Raises:
        ValueError: If the point is malformed or out of bounds.
    """
    if point is None:
        raise ValueError(f"{name} must not be None")
    if isinstance(point, (str, bytes)):
        raise ValueError(f"{name} must be a sequence [row, column]")
    try:
        seq = list(point)
    except TypeError as exc:
        raise ValueError(f"{name} must be a sequence [row, column]") from exc
    if len(seq) != 2:
        raise ValueError(f"{name} must contain exactly two values [row, column], got {len(seq)}")
    for value in seq:
        if isinstance(value, (bool, np.bool_)) or not isinstance(value, (int, np.integer)):
            raise ValueError(f"{name} coordinates must be integers, got {value!r}")
    row, col = int(seq[0]), int(seq[1])
    rows, cols = shape
    if not (0 <= row < rows and 0 <= col < cols):
        raise ValueError(
            f"{name} [{row}, {col}] is out of bounds for maze of shape ({rows}, {cols})"
        )
    return (row, col)


def parse_size(size):
    """Parse a maze size given as an int or a (rows, columns) pair.

    Raises:
        ValueError: For negative, non-integer, or too small sizes.
    """
    if isinstance(size, (list, tuple, np.ndarray)):
        if len(size) != 2:
            raise ValueError("size must be an int or a (rows, columns) pair")
        rows, cols = size[0], size[1]
    else:
        rows = cols = size
    for label, value in (("rows", rows), ("columns", cols)):
        if isinstance(value, (bool, np.bool_)) or not isinstance(value, (int, np.integer)):
            raise ValueError(f"maze size {label} must be an integer, got {value!r}")
        if value < 0:
            raise ValueError(f"maze size must not be negative, got {value}")
        if value < MIN_MAZE_DIMENSION:
            raise ValueError(
                f"maze size must be at least {MIN_MAZE_DIMENSION}, got {value}"
            )
    return int(rows), int(cols)


def cell_dimensions(rows, cols):
    """Return the number of logical cells for a matrix of rows x cols.

    Logical cells live at odd matrix coordinates (2i+1, 2j+1).
    """
    return (rows - 1) // 2, (cols - 1) // 2


def prepare_generation(size, start_point=None):
    """Validate generation inputs and compute start and end matrix points.

    The start point is snapped to the nearest logical cell at or before it.
    The end point is the bottom-right logical cell.

    Returns:
        (rows, cols, start, end) where start and end are (row, col) tuples.
    """
    rows, cols = parse_size(size)
    cell_rows, cell_cols = cell_dimensions(rows, cols)
    if start_point is None:
        start_point = (0, 0)
    r, c = to_point(start_point, (rows, cols), "start_point")
    si = min(r // 2, cell_rows - 1)
    sj = min(c // 2, cell_cols - 1)
    start = (2 * si + 1, 2 * sj + 1)
    end = (2 * (cell_rows - 1) + 1, 2 * (cell_cols - 1) + 1)
    return rows, cols, start, end


def open_neighbors(arr, node):
    """Yield in-bounds open 4-neighbours of node."""
    r, c = node
    rows, cols = arr.shape
    for dr, dc in DIRECTIONS:
        nr, nc = r + dr, c + dc
        if 0 <= nr < rows and 0 <= nc < cols and arr[nr, nc] == 0:
            yield (nr, nc)


def reachable_cells(arr, start):
    """Return the set of open cells reachable from start (BFS)."""
    seen = {start}
    queue = deque([start])
    while queue:
        node = queue.popleft()
        for nb in open_neighbors(arr, node):
            if nb not in seen:
                seen.add(nb)
                queue.append(nb)
    return seen


def count_components(arr):
    """Return the number of connected regions of open cells."""
    remaining = {tuple(p) for p in np.argwhere(arr == 0).tolist()}
    count = 0
    while remaining:
        start = next(iter(remaining))
        remaining -= reachable_cells(arr, start)
        count += 1
    return count


def prepare_search(maze_matrix, start_point, end_point):
    """Validate maze and endpoints for a pathfinding run.

    Returns:
        (arr, start, end) with start and end as (row, col) tuples.

    Raises:
        ValueError: On invalid input or if an endpoint is a wall.
    """
    arr = to_maze_array(maze_matrix)
    start = to_point(start_point, arr.shape, "start_point")
    end = to_point(end_point, arr.shape, "end_point")
    if arr[start] == 1:
        raise ValueError(f"start_point {list(start)} is a wall")
    if arr[end] == 1:
        raise ValueError(f"end_point {list(end)} is a wall")
    return arr, start, end


def reconstruct_path(parents, end):
    """Rebuild the list of (row, col) nodes from a parent map."""
    nodes = []
    node = end
    while node is not None:
        nodes.append(node)
        node = parents[node]
    nodes.reverse()
    return nodes


def build_result(path_nodes, explored, elapsed):
    """Build the standard solver result dictionary.

    Args:
        path_nodes: List of (row, col) tuples, empty if no path was found.
        explored: Number of nodes explored.
        elapsed: Search time in seconds.
    """
    found = len(path_nodes) > 0
    path = [[int(r), int(c)] for r, c in path_nodes]
    return {
        "found_solution": found,
        "path": path,
        "explored_nodes_count": int(explored),
        "path_length": len(path) - 1 if found else 0,
        "search_time": float(elapsed),
    }
