"""Shared grid utilities for maze generation, solving and validation."""

from collections import deque

import numpy as np

DIRECTIONS = ((-1, 0), (1, 0), (0, -1), (0, 1))
MIN_MAZE_DIMENSION = 3
OPEN = 0
WALL = 1


def normalize_size(size):
    """Return (rows, cols) from an integer or a pair of integers.

    Raises:
        TypeError: if the size has the wrong type.
        ValueError: if the size is negative or too small.
    """
    if isinstance(size, bool):
        raise TypeError("maze size must be an integer or a pair of integers")
    if isinstance(size, (int, np.integer)):
        rows = cols = int(size)
    else:
        try:
            values = list(size)
        except TypeError as exc:
            raise TypeError("maze size must be an integer or a pair of integers") from exc
        if len(values) != 2:
            raise ValueError("maze size must contain exactly two values (rows, columns)")
        for value in values:
            if isinstance(value, bool) or not isinstance(value, (int, np.integer)):
                raise TypeError("maze size values must be integers")
        rows, cols = int(values[0]), int(values[1])
    if rows < 0 or cols < 0:
        raise ValueError(f"maze size cannot be negative, got ({rows}, {cols})")
    if rows < MIN_MAZE_DIMENSION or cols < MIN_MAZE_DIMENSION:
        raise ValueError(
            f"maze dimensions must be at least {MIN_MAZE_DIMENSION}, got ({rows}, {cols})"
        )
    return rows, cols


def normalize_point(point, name="point"):
    """Return an (row, column) tuple of Python ints from a coordinate.

    Raises:
        TypeError: if the coordinate elements are not integers.
        ValueError: if the coordinate does not have exactly two elements.
    """
    if point is None:
        raise ValueError(f"{name} is None; expected [row, column]")
    try:
        arr = np.asarray(point)
    except Exception as exc:  # noqa: BLE001 - convert to meaningful error
        raise TypeError(f"{name} cannot be converted to coordinates: {exc}") from exc
    if arr.shape != (2,):
        raise ValueError(
            f"{name} must be [row, column] with exactly 2 elements, got shape {arr.shape}"
        )
    if np.issubdtype(arr.dtype, np.integer):
        pass
    elif (
        np.issubdtype(arr.dtype, np.floating)
        and np.all(np.isfinite(arr))
        and np.all(arr == np.floor(arr))
    ):
        arr = arr.astype(np.int64)
    else:
        raise TypeError(f"{name} coordinates must be integers, got dtype {arr.dtype}")
    return int(arr[0]), int(arr[1])


def ensure_maze_array(maze_matrix):
    """Validate a maze matrix and return a uint8 copy with values 0 and 1.

    Raises:
        ValueError: for None, empty, wrong-dimension or out-of-range matrices.
        TypeError: for non-numeric or unconvertible matrices.
    """
    if maze_matrix is None:
        raise ValueError("maze matrix is None")
    try:
        maze = np.asarray(maze_matrix)
    except Exception as exc:  # noqa: BLE001
        raise TypeError(f"maze matrix cannot be converted to a numpy array: {exc}") from exc
    if maze.size == 0:
        raise ValueError("maze matrix is empty")
    if maze.ndim != 2:
        raise ValueError(f"maze matrix must be 2-dimensional, got {maze.ndim} dimension(s)")
    if not (np.issubdtype(maze.dtype, np.number) or np.issubdtype(maze.dtype, np.bool_)):
        raise TypeError(f"maze matrix must contain numeric values, got dtype {maze.dtype}")
    invalid_mask = ~np.isin(maze, (0, 1))
    if np.any(invalid_mask):
        invalid = np.unique(maze[invalid_mask]).tolist()
        raise ValueError(
            "maze matrix values must be 0 (open) or 1 (wall); "
            f"invalid values found: {invalid[:10]}"
        )
    return maze.astype(np.uint8)


def prepare_search_inputs(maze_matrix, start_point, end_point):
    """Validate maze and endpoints for search. Returns (maze, start, end)."""
    maze = ensure_maze_array(maze_matrix)
    start = normalize_point(start_point, "start point")
    end = normalize_point(end_point, "end point")
    for name, point in (("start", start), ("end", end)):
        if not in_bounds(maze.shape, point):
            raise ValueError(
                f"{name} point {list(point)} is out of bounds for maze of shape {maze.shape}"
            )
        if maze[point] == WALL:
            raise ValueError(f"{name} point {list(point)} is a wall")
    return maze, start, end


def in_bounds(shape, node):
    """Return True when node lies inside a matrix of the given shape."""
    row, col = node
    return 0 <= row < shape[0] and 0 <= col < shape[1]


def neighbors(grid, node):
    """Return open 4-connected neighbours of node in a list-of-lists grid."""
    row, col = node
    rows = len(grid)
    cols = len(grid[0])
    result = []
    for d_row, d_col in DIRECTIONS:
        n_row, n_col = row + d_row, col + d_col
        if 0 <= n_row < rows and 0 <= n_col < cols and grid[n_row][n_col] == OPEN:
            result.append((n_row, n_col))
    return result


def reconstruct_path(parent, end):
    """Build a list of [row, column] coordinates from parent pointers."""
    path = []
    node = end
    while node is not None:
        path.append([node[0], node[1]])
        node = parent[node]
    path.reverse()
    return path


def build_result(found, path, explored, elapsed):
    """Create the standard search result dictionary."""
    return {
        "found_solution": bool(found),
        "path": path,
        "explored_nodes_count": int(explored),
        "path_length": len(path),
        "search_time": float(elapsed),
    }


def bfs_distances(grid, start):
    """Return a dict mapping each reachable node to its step distance."""
    dist = {start: 0}
    queue = deque([start])
    while queue:
        node = queue.popleft()
        for nb in neighbors(grid, node):
            if nb not in dist:
                dist[nb] = dist[node] + 1
                queue.append(nb)
    return dist


def count_components(grid):
    """Count connected regions of open cells in a list-of-lists grid."""
    rows = len(grid)
    cols = len(grid[0])
    seen = set()
    count = 0
    for row in range(rows):
        for col in range(cols):
            if grid[row][col] == OPEN and (row, col) not in seen:
                count += 1
                seen.add((row, col))
                queue = deque([(row, col)])
                while queue:
                    node = queue.popleft()
                    for nb in neighbors(grid, node):
                        if nb not in seen:
                            seen.add(nb)
                            queue.append(nb)
    return count


def lattice_anchor(point):
    """Return the lattice node (even row and column) at or before point."""
    row, col = point
    return (row // 2 * 2, col // 2 * 2)


def lattice_end(rows, cols):
    """Return the bottom-right lattice node used as the default exit."""
    return ((rows - 1) // 2 * 2, (cols - 1) // 2 * 2)


def carve_connection(maze, start, anchor):
    """Open start and an L-shaped passage from start to the lattice anchor."""
    row, col = start
    maze[row, col] = OPEN
    a_row, a_col = anchor
    while row != a_row:
        row += 1 if a_row > row else -1
        maze[row, col] = OPEN
    while col != a_col:
        col += 1 if a_col > col else -1
        maze[row, col] = OPEN
