"""Shared helpers used by the maze generators, solvers and validators.

Coordinate convention: every coordinate is a ``[row, column]`` pair of Python
integers. Maze matrices use ``0`` for open cells and ``1`` for walls.
"""

from collections import deque

import numpy as np

from config import OPEN_VALUE, WALL_VALUE

DIRECTIONS = ((-1, 0), (1, 0), (0, -1), (0, 1))

ALGORITHM_ALIASES = {
    "dfs": "dfs",
    "bfs": "bfs",
    "astar": "astar",
    "a*": "astar",
    "a_star": "astar",
    "prim": "prim",
}


def _is_int(value):
    return isinstance(value, (int, np.integer)) and not isinstance(value, (bool, np.bool_))


def normalize_algorithm(name, allowed):
    """Return the canonical algorithm key for ``name`` or raise ValueError."""
    if not isinstance(name, str):
        raise ValueError(
            f"algorithm must be a string, got {type(name).__name__}; "
            f"expected one of {', '.join(allowed)}"
        )
    key = ALGORITHM_ALIASES.get(name.strip().lower())
    if key is None or key not in allowed:
        raise ValueError(
            f"unsupported algorithm {name!r}; expected one of {', '.join(allowed)}"
        )
    return key


def normalize_point(point, name="point"):
    """Convert a coordinate into a ``[row, column]`` list of Python ints.

    Raises:
        ValueError: if the value is not a pair of integers.
    """
    if point is None:
        raise ValueError(f"{name} must not be None")
    if isinstance(point, np.ndarray):
        point = point.tolist()
    if not isinstance(point, (list, tuple)) or len(point) != 2:
        raise ValueError(f"{name} must be a coordinate pair [row, column], got {point!r}")
    values = []
    for value in point:
        if not _is_int(value):
            raise ValueError(f"{name} coordinates must be integers, got {value!r}")
        values.append(int(value))
    return values


def normalize_size(size):
    """Return ``(rows, cols)`` from an int or a pair of ints.

    Raises:
        ValueError: if the size is malformed or non-positive.
    """
    if isinstance(size, np.ndarray):
        size = size.tolist()
    if _is_int(size):
        rows = cols = int(size)
    elif isinstance(size, (list, tuple)) and len(size) == 2 and all(_is_int(v) for v in size):
        rows, cols = int(size[0]), int(size[1])
    else:
        raise ValueError(f"maze size must be an integer or a pair of integers, got {size!r}")
    if rows < 1 or cols < 1:
        raise ValueError(f"maze dimensions must be positive integers, got ({rows}, {cols})")
    return rows, cols


def prepare_start(shape, start_point):
    """Validate a generator start point and snap it onto the cell lattice.

    Cells of a generated maze live on even row/column indices, so an odd
    coordinate is snapped down to the nearest cell (e.g. [3, 5] -> [2, 4]).

    Raises:
        ValueError: if the start point is malformed or out of bounds.
    """
    if start_point is None:
        start_point = [0, 0]
    r, c = normalize_point(start_point, "start_point")
    if not (0 <= r < shape[0] and 0 <= c < shape[1]):
        raise ValueError(
            f"start point [{r}, {c}] is out of bounds for maze size {tuple(shape)}"
        )
    return (r - r % 2, c - c % 2)


def open_neighbors(maze, r, c):
    """Return the in-bounds open 4-neighbours of cell (r, c) as tuples."""
    result = []
    rows, cols = maze.shape
    for dr, dc in DIRECTIONS:
        nr, nc = r + dr, c + dc
        if 0 <= nr < rows and 0 <= nc < cols and maze[nr, nc] == OPEN_VALUE:
            result.append((nr, nc))
    return result


def reconstruct_path(parent, start, end):
    """Rebuild a ``[row, column]`` path from a parent mapping."""
    node = end
    nodes = [node]
    while node != start:
        node = parent[node]
        nodes.append(node)
    nodes.reverse()
    return [[int(r), int(c)] for r, c in nodes]


def farthest_open_cell(maze, start):
    """Return the open cell farthest (in steps) from ``start`` using BFS."""
    dist = {start: 0}
    queue = deque([start])
    best = start
    while queue:
        cur = queue.popleft()
        if dist[cur] > dist[best]:
            best = cur
        for nb in open_neighbors(maze, cur[0], cur[1]):
            if nb not in dist:
                dist[nb] = dist[cur] + 1
                queue.append(nb)
    return best


def prepare_search(maze_matrix, start_point, end_point):
    """Validate solver inputs and return ``(maze_array, start_tuple, end_tuple)``.

    Raises:
        ValueError: for malformed mazes, malformed points, out-of-bounds points
            or points located on walls.
    """
    maze = np.asarray(maze_matrix)
    if maze.ndim != 2 or maze.size == 0:
        raise ValueError("maze matrix must be a non-empty 2-D array")
    if maze.dtype.kind not in "iuf":
        raise ValueError(f"maze matrix must contain numeric values, got dtype {maze.dtype}")
    start = normalize_point(start_point, "start_point")
    end = normalize_point(end_point, "end_point")
    for name, point in (("start_point", start), ("end_point", end)):
        r, c = point
        if not (0 <= r < maze.shape[0] and 0 <= c < maze.shape[1]):
            raise ValueError(
                f"{name} {point} is out of bounds for maze shape {maze.shape}"
            )
        if maze[r, c] != OPEN_VALUE:
            raise ValueError(f"{name} {point} is a wall")
    return maze, (start[0], start[1]), (end[0], end[1])


def make_search_result(found, path, explored, elapsed):
    """Build the standard result dictionary returned by every solver."""
    return {
        "found_solution": bool(found),
        "path": path,
        "explored_nodes_count": int(explored),
        "path_length": len(path),
        "search_time": float(elapsed),
    }


WALL = WALL_VALUE
OPEN = OPEN_VALUE
