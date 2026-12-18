"""Shared helpers for maze generation, solving, validation and analysis."""

from collections import deque

import numpy as np

from config import ALGORITHM_ALIASES, DIRECTIONS, PATH_VALUE


def normalize_algorithm(name, supported):
    """Return the canonical algorithm key for ``name`` or None if unsupported."""
    if not isinstance(name, str):
        return None
    key = ALGORITHM_ALIASES.get(name.strip().lower())
    if key is None or key not in supported:
        return None
    return key


def ensure_matrix(maze_matrix):
    """Convert input to a validated 2-D numeric numpy array with values 0/1.

    Raises ValueError with a descriptive message when the input is invalid.
    """
    if maze_matrix is None:
        raise ValueError("maze matrix is None")
    if isinstance(maze_matrix, np.ndarray):
        matrix = maze_matrix
    else:
        try:
            matrix = np.asarray(maze_matrix)
        except (TypeError, ValueError) as exc:
            raise ValueError(
                f"maze matrix cannot be converted to a numeric array: {exc}"
            ) from exc
    if matrix.dtype.kind not in ("b", "i", "u", "f"):
        raise ValueError(f"maze matrix must be numeric, got dtype {matrix.dtype}")
    if matrix.size == 0:
        raise ValueError("maze matrix is empty")
    if matrix.ndim != 2:
        raise ValueError(f"maze matrix must be 2-D, got shape {matrix.shape}")
    if not np.isin(matrix, [0, 1]).all():
        raise ValueError("maze matrix contains values other than 0 and 1")
    return matrix


def parse_point(point, name="point"):
    """Parse a [row, column] pair into a list of Python ints."""
    if isinstance(point, np.ndarray):
        point = point.tolist()
    if not isinstance(point, (list, tuple)) or len(point) != 2:
        raise ValueError(f"{name} must be a [row, column] pair, got {point!r}")
    coords = []
    for value in point:
        if isinstance(value, bool) or not isinstance(value, (int, np.integer)):
            raise ValueError(f"{name} coordinates must be integers, got {value!r}")
        coords.append(int(value))
    return coords


def check_bounds(point, shape, name="point"):
    """Raise ValueError if ``point`` lies outside a maze of ``shape``."""
    rows, cols = shape
    r, c = point
    if not (0 <= r < rows and 0 <= c < cols):
        raise ValueError(
            f"{name} {list(point)} is out of bounds for maze of shape {rows}x{cols}"
        )


def validate_search_inputs(maze_matrix, start_point, end_point):
    """Validate matrix and endpoints for a search; return (matrix, start, end).

    start and end are returned as tuples of ints for internal use.
    """
    matrix = ensure_matrix(maze_matrix)
    start = parse_point(start_point, "start_point")
    end = parse_point(end_point, "end_point")
    check_bounds(start, matrix.shape, "start_point")
    check_bounds(end, matrix.shape, "end_point")
    start_t = (start[0], start[1])
    end_t = (end[0], end[1])
    if matrix[start_t] != PATH_VALUE:
        raise ValueError(f"start_point {start} is a wall")
    if matrix[end_t] != PATH_VALUE:
        raise ValueError(f"end_point {end} is a wall")
    return matrix, start_t, end_t


def iter_neighbors(node, shape):
    """Yield in-bounds 4-neighbours of ``node`` (tuples)."""
    rows, cols = shape
    r, c = node
    for dr, dc in DIRECTIONS:
        nr, nc = r + dr, c + dc
        if 0 <= nr < rows and 0 <= nc < cols:
            yield (nr, nc)


def bfs_distances(matrix, start):
    """Return a dict mapping every node reachable from ``start`` to its distance."""
    distances = {start: 0}
    queue = deque([start])
    while queue:
        current = queue.popleft()
        for nb in iter_neighbors(current, matrix.shape):
            if nb not in distances and matrix[nb] == PATH_VALUE:
                distances[nb] = distances[current] + 1
                queue.append(nb)
    return distances


def resolve_endpoints(matrix, start_point=None, end_point=None):
    """Return validated (start, end) as [row, col] lists.

    If start_point is None, the first open cell is used. If end_point is None,
    the open cell farthest (in steps) from start is used.
    """
    if start_point is None:
        open_cells = np.argwhere(matrix == PATH_VALUE)
        if open_cells.size == 0:
            raise ValueError("maze has no open cells")
        start = [int(open_cells[0][0]), int(open_cells[0][1])]
    else:
        start = parse_point(start_point, "start_point")
        check_bounds(start, matrix.shape, "start_point")
    if matrix[start[0], start[1]] != PATH_VALUE:
        raise ValueError(f"start_point {start} is a wall")

    if end_point is None:
        distances = bfs_distances(matrix, (start[0], start[1]))
        far = max(distances.items(), key=lambda item: (item[1], item[0]))[0]
        end = [far[0], far[1]]
    else:
        end = parse_point(end_point, "end_point")
        check_bounds(end, matrix.shape, "end_point")
        if matrix[end[0], end[1]] != PATH_VALUE:
            raise ValueError(f"end_point {end} is a wall")
    return start, end


def reconstruct_path(parent, end):
    """Rebuild a start->end path from a parent map; empty list if unreachable."""
    if end not in parent:
        return []
    path = []
    current = end
    while current is not None:
        path.append(current)
        current = parent[current]
    path.reverse()
    return path


def to_list(nodes):
    """Convert a sequence of (row, col) tuples to a list of [row, col] lists."""
    return [[int(r), int(c)] for r, c in nodes]


def build_result(found, path_nodes, solution_nodes, explored, elapsed):
    """Assemble the standard solver result dictionary."""
    return {
        "found_solution": bool(found),
        "path": to_list(path_nodes),
        "solution_path": to_list(solution_nodes),
        "explored_nodes_count": int(explored),
        "path_length": (len(solution_nodes) - 1) if found else 0,
        "search_time": float(elapsed),
    }
