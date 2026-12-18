"""Shared helpers for maze generation and pathfinding.

Maze encoding: 0 = open path cell, 1 = wall.
Coordinates: [row, column].
"""

from collections import deque

import numpy as np

DIRECTIONS = ((-1, 0), (1, 0), (0, -1), (0, 1))


def validate_grid(maze_matrix):
    """Validate a maze matrix and return it as a uint8 numpy array.

    Raises ValueError with a descriptive message on any problem.
    """
    if maze_matrix is None:
        raise ValueError("maze_matrix must not be None")
    try:
        grid = np.asarray(maze_matrix)
    except Exception as exc:  # noqa: BLE001 - convert to meaningful error
        raise ValueError(f"maze_matrix cannot be converted to an array: {exc}") from exc
    if grid.size == 0:
        raise ValueError("maze_matrix is empty")
    if grid.ndim != 2:
        raise ValueError(f"maze_matrix must be 2-dimensional, got {grid.ndim} dimension(s)")
    if grid.dtype.kind not in "biuf":
        raise ValueError(f"maze_matrix must be numeric, got dtype {grid.dtype}")
    if not np.isin(grid, (0, 1)).all():
        raise ValueError("maze_matrix may only contain 0 (path) and 1 (wall)")
    return grid.astype(np.uint8)


def normalize_point(point, name="point"):
    """Convert a [row, column] pair into a tuple of Python ints."""
    if point is None:
        raise ValueError(f"{name} must not be None")
    if isinstance(point, np.ndarray):
        point = point.tolist()
    if not isinstance(point, (list, tuple)) or len(point) != 2:
        raise ValueError(f"{name} must be a [row, column] pair")
    coords = []
    for value in point:
        if isinstance(value, bool) or not isinstance(value, (int, np.integer)):
            raise ValueError(f"{name} coordinates must be integers, got {value!r}")
        coords.append(int(value))
    return (coords[0], coords[1])


def check_endpoints(grid, start_point, end_point):
    """Normalize and verify start/end points lie on open cells inside the maze."""
    start = normalize_point(start_point, "start_point")
    end = normalize_point(end_point, "end_point")
    rows, cols = grid.shape
    for point, name in ((start, "start_point"), (end, "end_point")):
        if not (0 <= point[0] < rows and 0 <= point[1] < cols):
            raise ValueError(
                f"{name} {list(point)} is out of bounds for maze of shape {rows}x{cols}"
            )
        if grid[point[0], point[1]] != 0:
            raise ValueError(f"{name} {list(point)} is a wall, not a path cell")
    return start, end


def free_mask(grid):
    """Return a list-of-lists boolean mask where True means open path cell."""
    return (np.asarray(grid) == 0).tolist()


def free_neighbors(free, node):
    """Return the open orthogonal neighbours of node."""
    r, c = node
    rows = len(free)
    cols = len(free[0])
    result = []
    for dr, dc in DIRECTIONS:
        nr, nc = r + dr, c + dc
        if 0 <= nr < rows and 0 <= nc < cols and free[nr][nc]:
            result.append((nr, nc))
    return result


def reachable_from(free, start):
    """Return the set of open cells reachable from start (BFS)."""
    seen = {start}
    queue = deque([start])
    while queue:
        node = queue.popleft()
        for nb in free_neighbors(free, node):
            if nb not in seen:
                seen.add(nb)
                queue.append(nb)
    return seen


def count_components(free):
    """Count connected regions of open cells."""
    rows = len(free)
    cols = len(free[0])
    seen = set()
    components = 0
    for r in range(rows):
        for c in range(cols):
            if free[r][c] and (r, c) not in seen:
                components += 1
                seen |= reachable_from(free, (r, c))
    return components


def manhattan_distance(a, b):
    """Manhattan distance between two [row, column] nodes."""
    return abs(a[0] - b[0]) + abs(a[1] - b[1])


def reconstruct_path(parent, end):
    """Rebuild the path from start to end using a parent map."""
    path = []
    current = end
    while current is not None:
        path.append(current)
        current = parent[current]
    path.reverse()
    return path


def make_result(found, path, nodes_explored, search_time, visited=None):
    """Build the standard solver result dictionary."""
    return {
        "found": bool(found),
        "path": [[int(r), int(c)] for r, c in path],
        "nodes_explored": int(nodes_explored),
        "search_time": float(search_time),
        "path_length": len(path),
        "visited": visited,
    }
