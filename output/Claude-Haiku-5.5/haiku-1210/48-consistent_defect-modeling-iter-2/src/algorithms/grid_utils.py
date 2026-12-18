"""Shared grid utilities for maze generation, solving and validation.

Conventions:
- Maze matrices are 2-D integer arrays. 0 marks a passable path cell and
  1 marks a wall.
- All coordinates use [row, column] order.
"""
from collections import deque

import numpy as np

DIRECTIONS = ((-1, 0), (1, 0), (0, -1), (0, 1))  # N, S, W, E
MIN_MAZE_SIDE = 3


def normalize_coordinate(point, name="point"):
    """Convert a [row, column] pair into a tuple of Python ints."""
    if point is None:
        raise ValueError(f"{name} must not be None")
    if isinstance(point, (str, bytes, dict)):
        raise TypeError(f"{name} must be a sequence [row, column]")
    try:
        items = list(point)
    except TypeError as exc:
        raise TypeError(f"{name} must be a sequence [row, column]") from exc
    if len(items) != 2:
        raise ValueError(
            f"{name} must contain exactly two values [row, column], got {len(items)}"
        )
    result = []
    for value in items:
        if isinstance(value, (bool, np.bool_, str, bytes)):
            raise TypeError(f"{name} values must be integers, got {value!r}")
        if isinstance(value, (float, np.floating)):
            if not float(value).is_integer():
                raise TypeError(f"{name} values must be integers, got {value!r}")
            result.append(int(value))
        elif isinstance(value, (int, np.integer)):
            result.append(int(value))
        else:
            raise TypeError(f"{name} values must be integers, got {value!r}")
    return (result[0], result[1])


def coerce_maze_matrix(maze_matrix):
    """Convert input into a non-empty 2-D integer numpy array.

    Raises ValueError for None, empty or wrongly shaped input, and TypeError
    for non-numeric content.
    """
    if maze_matrix is None:
        raise ValueError("maze matrix must not be None")
    try:
        arr = np.asarray(maze_matrix)
    except (ValueError, TypeError) as exc:
        raise TypeError("maze matrix must be a rectangular numeric array") from exc
    if arr.size == 0:
        raise ValueError("maze matrix is empty")
    if arr.ndim != 2:
        raise ValueError(
            f"maze matrix must be 2-dimensional, got {arr.ndim} dimensions"
        )
    if arr.dtype == np.bool_:
        return arr.astype(np.uint8)
    if not np.issubdtype(arr.dtype, np.integer):
        raise TypeError(
            f"maze matrix must contain integer values, got dtype {arr.dtype}"
        )
    return arr


def validate_size(size):
    """Return (rows, cols) for a maze size given as an int or a pair."""
    if isinstance(size, (bool, np.bool_)):
        raise TypeError("size must be an int or a (rows, cols) pair")
    if isinstance(size, (int, np.integer)):
        rows = cols = int(size)
    else:
        try:
            items = list(size)
        except TypeError as exc:
            raise TypeError("size must be an int or a (rows, cols) pair") from exc
        if len(items) != 2:
            raise ValueError("size must contain exactly two values (rows, cols)")
        for value in items:
            if isinstance(value, (bool, np.bool_)) or not isinstance(
                value, (int, np.integer)
            ):
                raise TypeError(f"size values must be integers, got {value!r}")
        rows, cols = int(items[0]), int(items[1])
    if rows <= 0 or cols <= 0:
        raise ValueError(f"maze size must be positive, got {(rows, cols)}")
    if rows < MIN_MAZE_SIDE or cols < MIN_MAZE_SIDE:
        raise ValueError(
            f"maze size must be at least {MIN_MAZE_SIDE}x{MIN_MAZE_SIDE}, got {(rows, cols)}"
        )
    return rows, cols


def cell_grid_shape(rows, cols):
    """Number of logical cells (n_rows, n_cols) that fit in a rows x cols matrix.

    Logical cell (i, j) is stored at matrix position (2i+1, 2j+1).
    """
    return (rows - 1) // 2, (cols - 1) // 2


def snap_to_cell(point, rows, cols, name="start_point"):
    """Map a matrix coordinate onto a logical cell index (cell_row, cell_col).

    Out-of-bounds coordinates raise ValueError. Wall positions snap to the
    nearest cell at or above-left of them.
    """
    row, col = normalize_coordinate(point, name)
    if not (0 <= row < rows and 0 <= col < cols):
        raise ValueError(
            f"{name} {[row, col]} is out of bounds for maze shape {(rows, cols)}"
        )
    n_rows, n_cols = cell_grid_shape(rows, cols)
    cell_r = min(max((row - 1) // 2, 0), n_rows - 1)
    cell_c = min(max((col - 1) // 2, 0), n_cols - 1)
    return cell_r, cell_c


def iter_neighbors(node, shape):
    """Yield in-bounds 4-neighbours of ``node`` in N, S, W, E order."""
    r, c = node
    height, width = shape
    for dr, dc in DIRECTIONS:
        nr, nc = r + dr, c + dc
        if 0 <= nr < height and 0 <= nc < width:
            yield (nr, nc)


def prepare_search(maze_matrix, start_point, end_point):
    """Validate search inputs and return (passable_mask, start, end).

    passable_mask is a boolean array where True means a path cell (value 0).
    """
    arr = coerce_maze_matrix(maze_matrix)
    start = normalize_coordinate(start_point, "start_point")
    end = normalize_coordinate(end_point, "end_point")
    rows, cols = arr.shape
    for label, point in (("start_point", start), ("end_point", end)):
        if not (0 <= point[0] < rows and 0 <= point[1] < cols):
            raise ValueError(
                f"{label} {list(point)} is out of bounds for maze shape {(rows, cols)}"
            )
    passable = arr == 0
    if not passable[start]:
        raise ValueError(f"start_point {list(start)} is a wall, not a path cell")
    if not passable[end]:
        raise ValueError(f"end_point {list(end)} is a wall, not a path cell")
    return passable, start, end


def to_coordinate_list(nodes):
    """Convert an iterable of (row, col) tuples to a list of [row, col] lists."""
    return [[int(r), int(c)] for r, c in nodes]


def reconstruct_path(parent, end):
    """Rebuild a start-to-end path from a parent map."""
    path = []
    node = end
    while node is not None:
        path.append(node)
        node = parent[node]
    path.reverse()
    return path


def build_search_result(found, path, explored, elapsed, visit_order=None):
    """Create the standard solver result dictionary."""
    coords = to_coordinate_list(path)
    return {
        "found_solution": bool(found),
        "path": coords,
        "explored_nodes_count": int(explored),
        "path_length": len(coords),
        "search_time": float(elapsed),
        "visit_order": to_coordinate_list(visit_order or []),
    }


def is_reachable(open_mask, start, end):
    """Return True when ``end`` can be reached from ``start`` over open cells."""
    mask = np.asarray(open_mask, dtype=bool)
    if not mask[start] or not mask[end]:
        return False
    shape = mask.shape
    seen = np.zeros(shape, dtype=bool)
    seen[start] = True
    queue = deque([start])
    while queue:
        current = queue.popleft()
        if current == end:
            return True
        for nxt in iter_neighbors(current, shape):
            if mask[nxt] and not seen[nxt]:
                seen[nxt] = True
                queue.append(nxt)
    return False


def count_open_components(open_mask):
    """Count connected components of open cells in a boolean mask."""
    mask = np.asarray(open_mask, dtype=bool)
    shape = mask.shape
    seen = np.zeros(shape, dtype=bool)
    components = 0
    for r, c in np.argwhere(mask):
        r, c = int(r), int(c)
        if seen[r, c]:
            continue
        components += 1
        seen[r, c] = True
        stack = [(r, c)]
        while stack:
            current = stack.pop()
            for nxt in iter_neighbors(current, shape):
                if mask[nxt] and not seen[nxt]:
                    seen[nxt] = True
                    stack.append(nxt)
    return components
