"""Shared grid helpers for maze generation, solving and validation.

Coordinate convention: every point is a [row, col] pair of Python ints.
"""

from collections import deque

import numpy as np

from config import DIRECTIONS, PATH_VALUE


def normalize_size(size):
    """Convert a size argument into a (rows, cols) tuple of positive ints.

    Raises:
        ValueError: If size is not an int or pair of ints, or is not positive.
    """
    if isinstance(size, bool):
        raise ValueError("size must be an integer or a pair of integers")
    if isinstance(size, (int, np.integer)):
        rows = cols = int(size)
    elif isinstance(size, (list, tuple)) and len(size) == 2:
        if any(isinstance(v, bool) or not isinstance(v, (int, np.integer)) for v in size):
            raise ValueError("size entries must be integers")
        rows, cols = int(size[0]), int(size[1])
    else:
        raise ValueError("size must be an integer or a pair (rows, cols)")
    if rows <= 0 or cols <= 0:
        raise ValueError(f"maze size must be positive, got {(rows, cols)}")
    return rows, cols


def to_point(point, name="point"):
    """Convert a [row, col] sequence into a tuple of Python ints.

    Raises:
        ValueError: If the point is missing, malformed or non-integer.
    """
    if point is None:
        raise ValueError(f"{name} must not be None")
    if isinstance(point, np.ndarray):
        point = point.tolist()
    if not isinstance(point, (list, tuple)) or len(point) != 2:
        raise ValueError(f"{name} must be a [row, col] sequence of length 2")
    r, c = point
    for v in (r, c):
        if isinstance(v, bool) or not isinstance(v, (int, np.integer)):
            raise ValueError(f"{name} coordinates must be integers, got {point!r}")
    return int(r), int(c)


def check_matrix(maze_matrix):
    """Validate a maze matrix and return it as a uint8 numpy array.

    Raises:
        ValueError: With a descriptive message for None, non-array, empty,
            non-numeric, non-2D or non-binary inputs.
    """
    if maze_matrix is None:
        raise ValueError("maze_matrix must not be None")
    if not isinstance(maze_matrix, (np.ndarray, list, tuple)):
        raise ValueError(
            f"maze_matrix must be a numpy.ndarray, got {type(maze_matrix).__name__}"
        )
    try:
        arr = np.array(maze_matrix)
    except (ValueError, TypeError) as exc:
        raise ValueError(f"maze_matrix cannot be converted to a numeric array: {exc}") from exc
    if arr.size == 0:
        raise ValueError("maze_matrix is empty")
    if arr.dtype.kind not in "biu":
        raise ValueError(
            f"maze_matrix must contain numeric 0/1 values, got dtype {arr.dtype}"
        )
    if arr.ndim != 2:
        raise ValueError(f"maze_matrix must be 2-dimensional, got {arr.ndim} dimensions")
    if not np.isin(arr, (0, 1)).all():
        raise ValueError("maze_matrix may only contain 0 (path) and 1 (wall) values")
    return arr.astype(np.uint8)


def snap_to_cell(point):
    """Snap a matrix coordinate to the cell grid (cells live at even coordinates)."""
    r, c = point
    return 2 * (r // 2), 2 * (c // 2)


def validate_start_in_size(start_point, rows, cols):
    """Validate a start point against a maze size and snap it to a cell.

    Returns:
        (row, col) tuple of the actual starting cell.

    Raises:
        ValueError: If the point is malformed or out of bounds.
    """
    r, c = to_point(start_point, "start_point")
    if not (0 <= r < rows and 0 <= c < cols):
        raise ValueError(
            f"start_point {[r, c]} is out of bounds for maze size {rows}x{cols}"
        )
    return snap_to_cell((r, c))


def check_open_point(maze, point, name="point"):
    """Validate that point lies inside the maze on a path cell.

    Returns:
        (row, col) tuple.

    Raises:
        ValueError: If out of bounds or on a wall.
    """
    r, c = to_point(point, name)
    if not (0 <= r < maze.shape[0] and 0 <= c < maze.shape[1]):
        raise ValueError(f"{name} {[r, c]} is out of bounds for maze of shape {maze.shape}")
    if maze[r, c] != PATH_VALUE:
        raise ValueError(f"{name} {[r, c]} is a wall (value 1); it must be a path cell (value 0)")
    return r, c


def prepare_search(maze_matrix, start_point, end_point):
    """Validate maze and endpoints for a search.

    Returns:
        (maze uint8 array, start tuple, end tuple).

    Raises:
        ValueError: On any invalid input.
    """
    maze = check_matrix(maze_matrix)
    start = check_open_point(maze, start_point, "start_point")
    end = check_open_point(maze, end_point, "end_point")
    return maze, start, end


def neighbors(maze, r, c):
    """Yield open orthogonal neighbours of (r, c) as (row, col) tuples."""
    rows, cols = maze.shape
    for dr, dc in DIRECTIONS:
        nr, nc = r + dr, c + dc
        if 0 <= nr < rows and 0 <= nc < cols and maze[nr, nc] == PATH_VALUE:
            yield (nr, nc)


def bfs_distances(maze, start):
    """Return an int64 matrix of step distances from start (-1 if unreachable)."""
    dist = np.full(maze.shape, -1, dtype=np.int64)
    dist[start] = 0
    queue = deque([start])
    while queue:
        cur = queue.popleft()
        for nb in neighbors(maze, *cur):
            if dist[nb] < 0:
                dist[nb] = dist[cur] + 1
                queue.append(nb)
    return dist


def count_open_components(maze):
    """Count connected regions formed by open (0) cells."""
    visited = np.zeros(maze.shape, dtype=bool)
    count = 0
    rows_idx, cols_idx = np.nonzero(maze == PATH_VALUE)
    for r, c in zip(rows_idx.tolist(), cols_idx.tolist()):
        if visited[r, c]:
            continue
        count += 1
        visited[r, c] = True
        queue = deque([(r, c)])
        while queue:
            cur = queue.popleft()
            for nb in neighbors(maze, *cur):
                if not visited[nb]:
                    visited[nb] = True
                    queue.append(nb)
    return count


def reconstruct_path(parent, end):
    """Rebuild the path from a parent map ending at end (start maps to None)."""
    path = []
    cur = end
    while cur is not None:
        path.append(cur)
        cur = parent[cur]
    path.reverse()
    return path


def points_to_lists(points):
    """Convert a sequence of (row, col) tuples to [[row, col], ...] lists."""
    return [[int(r), int(c)] for r, c in points]


def build_result(found, path, explored, elapsed):
    """Build the standard solver result dictionary."""
    path_list = points_to_lists(path) if found else []
    return {
        "found_solution": bool(found),
        "path": path_list,
        "explored_nodes_count": int(explored),
        "search_time": float(elapsed),
        "path_length": len(path_list),
    }
