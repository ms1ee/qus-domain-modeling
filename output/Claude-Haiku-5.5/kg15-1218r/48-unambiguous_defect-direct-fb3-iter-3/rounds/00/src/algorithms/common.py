"""Shared helper functions for generators, solvers, validators and utilities."""

import numbers
from collections import deque

import numpy as np

from config import (
    ALGORITHM_ALIASES,
    DIRECTIONS,
    MAX_MAZE_SIZE,
    MIN_MAZE_SIZE,
    PATH_VALUE,
    WALL_VALUE,
)


def as_maze_array(maze_matrix):
    """Validate a maze matrix and return it as a uint8 numpy array of 0/1 values.

    Raises ValueError with a descriptive message for invalid input.
    """
    if maze_matrix is None:
        raise ValueError("maze matrix must not be None")
    try:
        arr = np.asarray(maze_matrix)
    except Exception as exc:
        raise ValueError(f"maze matrix cannot be converted to an array: {exc}") from exc
    if arr.size == 0:
        raise ValueError("maze matrix is empty")
    if arr.ndim != 2:
        raise ValueError(f"maze matrix must be 2-dimensional, got {arr.ndim} dimension(s)")
    if arr.dtype.kind not in "biuf":
        raise ValueError(f"maze matrix must contain numeric values only, got dtype {arr.dtype}")
    if not np.all((arr == 0) | (arr == 1)):
        raise ValueError("maze matrix values must be 0 (path) or 1 (wall)")
    return arr.astype(np.uint8)


def to_point(point, name="point"):
    """Convert a coordinate-like input into a [row, column] list of ints."""
    if point is None:
        raise ValueError(f"{name} must not be None")
    try:
        arr = np.asarray(point)
    except Exception as exc:
        raise ValueError(f"{name} cannot be converted to coordinates: {exc}") from exc
    if arr.shape != (2,):
        raise ValueError(
            f"{name} must be a coordinate pair [row, column], got shape {arr.shape}"
        )
    if arr.dtype.kind not in "iuf":
        raise ValueError(f"{name} must contain numeric integer values, got dtype {arr.dtype}")
    if not np.all(np.mod(arr, 1) == 0):
        raise ValueError(f"{name} must contain integer coordinates, got {arr.tolist()}")
    return [int(arr[0]), int(arr[1])]


def check_point_in_maze(maze, point, name="point"):
    """Validate that a point lies inside the maze bounds and return [row, col]."""
    r, c = to_point(point, name)
    rows, cols = maze.shape
    if not (0 <= r < rows and 0 <= c < cols):
        raise ValueError(
            f"{name} {[r, c]} is out of bounds for maze of shape {tuple(maze.shape)}"
        )
    return [r, c]


def prepare_search(maze_matrix, start_point, end_point):
    """Validate maze and endpoints for a search; return (maze, start, end)."""
    maze = as_maze_array(maze_matrix)
    start = check_point_in_maze(maze, start_point, "start_point")
    end = check_point_in_maze(maze, end_point, "end_point")
    if maze[start[0], start[1]] == WALL_VALUE:
        raise ValueError(f"start_point {start} is a wall cell")
    if maze[end[0], end[1]] == WALL_VALUE:
        raise ValueError(f"end_point {end} is a wall cell")
    return maze, start, end


def normalize_algorithm(name, allowed):
    """Normalize an algorithm name (case-insensitive, with aliases) and validate it."""
    if not isinstance(name, str):
        raise ValueError(f"algorithm name must be a string, got {type(name).__name__}")
    key = name.strip().lower()
    key = ALGORITHM_ALIASES.get(key, key)
    if key not in allowed:
        raise ValueError(
            f"unsupported algorithm '{name}'; supported: {', '.join(allowed)}"
        )
    return key


def neighbors(maze, r, c):
    """Yield open (path) orthogonal neighbours of cell (r, c)."""
    rows, cols = maze.shape
    for dr, dc in DIRECTIONS:
        nr, nc = r + dr, c + dc
        if 0 <= nr < rows and 0 <= nc < cols and maze[nr, nc] == PATH_VALUE:
            yield (nr, nc)


def reconstruct_path(parent, start, end):
    """Build a [row, col] list path from start to end using a parent map."""
    path = [end]
    cur = end
    while cur != start:
        cur = parent[cur]
        path.append(cur)
    path.reverse()
    return [[int(r), int(c)] for r, c in path]


def make_result(algorithm, path, explored, elapsed):
    """Assemble the standard solver result dictionary."""
    return {
        "algorithm": algorithm,
        "found_solution": len(path) > 0,
        "path": path,
        "explored_nodes_count": int(explored),
        "path_length": len(path),
        "search_time": float(elapsed),
    }


def bfs_distances(maze, start):
    """Return an int array of shortest step distances from start (-1 if unreachable)."""
    dist = np.full(maze.shape, -1, dtype=np.int64)
    s = (int(start[0]), int(start[1]))
    dist[s] = 0
    queue = deque([s])
    while queue:
        cur = queue.popleft()
        for nb in neighbors(maze, cur[0], cur[1]):
            if dist[nb] < 0:
                dist[nb] = dist[cur] + 1
                queue.append(nb)
    return dist


def count_open_components(maze):
    """Count the number of connected regions formed by open (path) cells."""
    rows, cols = maze.shape
    visited = np.zeros(maze.shape, dtype=bool)
    count = 0
    for r in range(rows):
        for c in range(cols):
            if maze[r, c] == PATH_VALUE and not visited[r, c]:
                count += 1
                visited[r, c] = True
                stack = [(r, c)]
                while stack:
                    cr, cc = stack.pop()
                    for nb in neighbors(maze, cr, cc):
                        if not visited[nb]:
                            visited[nb] = True
                            stack.append(nb)
    return count


def resolve_size(size):
    """Convert size (int or (rows, cols)) into validated (rows, cols) ints."""
    if isinstance(size, bool):
        raise ValueError("size must be an integer or a pair (rows, columns)")
    if isinstance(size, numbers.Integral):
        dims = (size, size)
    elif isinstance(size, (list, tuple, np.ndarray)) and len(size) == 2:
        dims = tuple(size)
    else:
        raise ValueError("size must be an integer or a pair (rows, columns)")
    for d in dims:
        if isinstance(d, bool) or not isinstance(d, numbers.Integral):
            raise ValueError(f"maze dimensions must be integers, got {d!r}")
    rows, cols = int(dims[0]), int(dims[1])
    for name, d in (("rows", rows), ("columns", cols)):
        if d < MIN_MAZE_SIZE:
            raise ValueError(f"maze {name} must be at least {MIN_MAZE_SIZE}, got {d}")
        if d > MAX_MAZE_SIZE:
            raise ValueError(f"maze {name} must be at most {MAX_MAZE_SIZE}, got {d}")
    return rows, cols


def resolve_start_cell(start_point, rows, cols):
    """Validate a generation start point and snap it to the nearest cell (even) position.

    Returns the snapped [row, col] used as the actual start point.
    """
    r, c = to_point(start_point, "start_point")
    if not (0 <= r < rows and 0 <= c < cols):
        raise ValueError(
            f"start_point {[r, c]} is out of bounds for maze of shape {(rows, cols)}"
        )
    return [r - r % 2, c - c % 2]


def cell_grid_shape(rows, cols):
    """Return the (cell_rows, cell_cols) grid for a maze with the given dimensions."""
    last_r = rows - 1 if (rows - 1) % 2 == 0 else rows - 2
    last_c = cols - 1 if (cols - 1) % 2 == 0 else cols - 2
    return last_r // 2 + 1, last_c // 2 + 1


def find_farthest_point(maze, start):
    """Return the [row, col] reachable open cell farthest from start."""
    dist = bfs_distances(maze, start)
    idx = np.unravel_index(int(np.argmax(dist)), dist.shape)
    return [int(idx[0]), int(idx[1])]
