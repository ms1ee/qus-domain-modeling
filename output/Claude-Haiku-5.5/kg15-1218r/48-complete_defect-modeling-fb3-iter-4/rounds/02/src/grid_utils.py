"""Shared grid helpers used by generators, solvers, and validators.

Coordinates are always [row, column] lists when exposed to callers and
(row, column) tuples of Python ints internally.
"""

from collections import deque
import time

import numpy as np

DIRECTIONS = ((-1, 0), (1, 0), (0, -1), (0, 1))


def _is_int(value):
    return isinstance(value, (int, np.integer)) and not isinstance(value, bool)


def normalize_size(size):
    """Return (rows, columns) for an int or a (rows, columns) pair.

    Raises ValueError with a descriptive message on invalid input.
    """
    if isinstance(size, (list, tuple)) and len(size) == 2 and all(_is_int(v) for v in size):
        rows, cols = int(size[0]), int(size[1])
    elif _is_int(size):
        rows = cols = int(size)
    else:
        raise ValueError(
            f"maze size must be a positive integer or a (rows, columns) pair, got {size!r}"
        )
    if rows < 1 or cols < 1:
        raise ValueError(f"maze size must be positive, got {rows}x{cols}")
    return rows, cols


def normalize_coordinate(point, shape, label="coordinate"):
    """Convert a [row, column] point into a tuple of ints, checking bounds."""
    if isinstance(point, np.ndarray):
        point = point.tolist()
    if not isinstance(point, (list, tuple)) or len(point) != 2:
        raise ValueError(f"{label} must be a [row, column] pair, got {point!r}")
    values = []
    for value in point:
        if not _is_int(value):
            raise ValueError(f"{label} values must be integers, got {value!r}")
        values.append(int(value))
    row, col = values
    if not (0 <= row < shape[0] and 0 <= col < shape[1]):
        raise ValueError(
            f"{label} [{row}, {col}] is out of bounds for maze of shape "
            f"{shape[0]}x{shape[1]}"
        )
    return row, col


def coerce_matrix(maze_matrix):
    """Validate a maze matrix and return it as a numpy array.

    Raises ValueError with a clear description when the matrix is unusable.
    """
    if maze_matrix is None:
        raise ValueError("maze matrix is None")
    try:
        arr = np.asarray(maze_matrix)
    except Exception as exc:  # noqa: BLE001 - convert any conversion failure
        raise ValueError(f"maze matrix could not be converted to an array: {exc}") from exc
    if arr.size == 0:
        raise ValueError("maze matrix is empty")
    if arr.ndim != 2:
        raise ValueError(f"maze matrix must be 2-dimensional, got {arr.ndim} dimension(s)")
    if arr.dtype.kind not in "biuf":
        raise ValueError(f"maze matrix must contain numeric values, got dtype {arr.dtype}")
    if not np.all((arr == 0) | (arr == 1)):
        unique = np.unique(arr)
        preview = ", ".join(str(v) for v in unique[:5])
        raise ValueError(
            f"maze matrix values must be 0 (open) or 1 (wall); found values: {preview}"
        )
    return arr


def open_mask_from(maze_matrix):
    """Return a boolean mask that is True where the maze is open (value 0)."""
    arr = coerce_matrix(maze_matrix)
    return arr == 0


def prepare_search(maze_matrix, start_point, end_point):
    """Validate search inputs. Returns (open_mask, start_tuple, end_tuple)."""
    open_mask = open_mask_from(maze_matrix)
    shape = open_mask.shape
    start = normalize_coordinate(start_point, shape, "start point")
    end = normalize_coordinate(end_point, shape, "end point")
    if not open_mask[start]:
        raise ValueError(f"start point [{start[0]}, {start[1]}] is a wall")
    if not open_mask[end]:
        raise ValueError(f"end point [{end[0]}, {end[1]}] is a wall")
    return open_mask, start, end


def neighbors(open_mask, node):
    """Yield the 4-connected open neighbours of node."""
    rows, cols = open_mask.shape
    row, col = node
    for d_row, d_col in DIRECTIONS:
        n_row, n_col = row + d_row, col + d_col
        if 0 <= n_row < rows and 0 <= n_col < cols and open_mask[n_row, n_col]:
            yield (n_row, n_col)


def reconstruct_path(parents, end):
    """Rebuild the path from start to end by following parent links."""
    path = []
    node = end
    while node is not None:
        path.append(node)
        node = parents[node]
    path.reverse()
    return path


def build_result(path, explored, start_time):
    """Build the standard search result dictionary."""
    path_list = [[int(r), int(c)] for r, c in path]
    return {
        "found_solution": len(path_list) > 0,
        "path": path_list,
        "explored_nodes_count": int(explored),
        "path_length": max(len(path_list) - 1, 0),
        "search_time": float(time.perf_counter() - start_time),
    }


def error_result(message):
    """Build a failed search result containing an error description."""
    result = build_result([], 0, time.perf_counter())
    result["error"] = message
    return result


def count_components(open_mask):
    """Count the 4-connected regions formed by open cells."""
    rows, cols = open_mask.shape
    seen = np.zeros((rows, cols), dtype=bool)
    components = 0
    for r in range(rows):
        for c in range(cols):
            if open_mask[r, c] and not seen[r, c]:
                components += 1
                seen[r, c] = True
                queue = deque([(r, c)])
                while queue:
                    node = queue.popleft()
                    for nb in neighbors(open_mask, node):
                        if not seen[nb]:
                            seen[nb] = True
                            queue.append(nb)
    return components


def is_connected(open_mask):
    """True when all open cells form exactly one connected region."""
    return count_components(open_mask) == 1
