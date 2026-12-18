"""Shared helpers for maze generation and search algorithms.

Coordinate convention: every point is a [row, column] pair.
Maze convention: 0 = path (open), 1 = wall.
Generated mazes place logical cells at even indices, with walls between them
at odd indices, which guarantees a perfect (acyclic, connected) maze.
"""

from collections import deque

import numpy as np

DIRECTIONS = ((-1, 0), (1, 0), (0, -1), (0, 1))
PATH_VALUE = 0
WALL_VALUE = 1


def ensure_maze_array(maze_matrix, name="maze matrix"):
    """Validate a maze matrix and return it as a uint8 numpy array.

    Raises:
        ValueError: With a descriptive message for None, empty, non-2D,
            non-numeric or non-0/1 matrices.
    """
    if maze_matrix is None:
        raise ValueError(f"{name} must not be None")
    try:
        arr = np.asarray(maze_matrix)
    except (ValueError, TypeError) as exc:
        raise ValueError(f"{name} cannot be converted to a numpy array: {exc}") from exc
    if arr.size == 0:
        raise ValueError(f"{name} must not be empty")
    if arr.ndim != 2:
        raise ValueError(f"{name} must be 2-dimensional, got {arr.ndim} dimensions")
    if arr.dtype.kind not in "biu":
        raise ValueError(f"{name} must have an integer or boolean dtype, got {arr.dtype}")
    if not np.isin(arr, (PATH_VALUE, WALL_VALUE)).all():
        raise ValueError(f"{name} may only contain 0 (path) and 1 (wall) values")
    return arr.astype(np.uint8)


def normalize_point(point, name="point"):
    """Convert a [row, col] sequence into a tuple of Python ints.

    Raises:
        ValueError: If the point is not a two-element integer sequence.
    """
    if point is None:
        raise ValueError(f"{name} must not be None")
    if isinstance(point, (str, bytes, dict)):
        raise ValueError(f"{name} must be a [row, col] sequence")
    try:
        items = list(point)
    except TypeError as exc:
        raise ValueError(f"{name} must be a [row, col] sequence") from exc
    if len(items) != 2:
        raise ValueError(f"{name} must contain exactly two coordinates [row, col]")
    coords = []
    for value in items:
        if isinstance(value, (bool, np.bool_)):
            raise ValueError(f"{name} coordinates must be integers, got {value!r}")
        if isinstance(value, (int, np.integer)):
            coords.append(int(value))
        elif isinstance(value, (float, np.floating)) and float(value).is_integer():
            coords.append(int(value))
        else:
            raise ValueError(f"{name} coordinates must be integers, got {value!r}")
    return (coords[0], coords[1])


def cell_grid_shape(rows, cols):
    """Return the number of logical cells per axis for a maze of the given shape."""
    return ((rows + 1) // 2, (cols + 1) // 2)


def check_point_on_grid(point, grid, rows, cols, name):
    """Ensure a point lies inside the maze and is an open path cell."""
    r, c = point
    if not (0 <= r < rows and 0 <= c < cols):
        raise ValueError(
            f"{name} {list(point)} is out of bounds for maze of shape ({rows}, {cols})"
        )
    if not grid[r][c]:
        raise ValueError(f"{name} {list(point)} is a wall (value 1)")


def prepare_search(maze_matrix, start_point, end_point):
    """Validate search inputs and build the boolean open-cell grid.

    Returns:
        tuple: (grid, rows, cols, start, end) where grid is a list of lists of bool.

    Raises:
        ValueError: On any invalid maze, coordinate or wall endpoint.
    """
    maze = ensure_maze_array(maze_matrix)
    rows, cols = maze.shape
    grid = (maze == PATH_VALUE).tolist()
    start = normalize_point(start_point, "start point")
    end = normalize_point(end_point, "end point")
    check_point_on_grid(start, grid, rows, cols, "start point")
    check_point_on_grid(end, grid, rows, cols, "end point")
    return grid, rows, cols, start, end


def iter_neighbors(grid, rows, cols, node):
    """Yield in-bounds open 4-connected neighbours of node."""
    r, c = node
    for dr, dc in DIRECTIONS:
        nr, nc = r + dr, c + dc
        if 0 <= nr < rows and 0 <= nc < cols and grid[nr][nc]:
            yield (nr, nc)


def reconstruct_path(parents, end):
    """Rebuild a [row, col] path list from a parent map ending at end."""
    path = []
    node = end
    while node is not None:
        path.append(node)
        node = parents[node]
    path.reverse()
    return [[r, c] for r, c in path]


def make_result(found, path, explored, elapsed):
    """Build the standard search result dictionary."""
    return {
        "found_solution": bool(found),
        "path": path,
        "explored_nodes_count": int(explored),
        "path_length": len(path),
        "search_time": float(elapsed),
    }


def is_reachable(grid, rows, cols, start, end):
    """Return True if end can be reached from start through open cells."""
    seen = {start}
    queue = deque([start])
    while queue:
        node = queue.popleft()
        if node == end:
            return True
        for nb in iter_neighbors(grid, rows, cols, node):
            if nb not in seen:
                seen.add(nb)
                queue.append(nb)
    return False


def count_open_components(grid, rows, cols):
    """Count connected regions of open cells in the grid."""
    seen = [[False] * cols for _ in range(rows)]
    count = 0
    for r in range(rows):
        for c in range(cols):
            if grid[r][c] and not seen[r][c]:
                count += 1
                seen[r][c] = True
                stack = [(r, c)]
                while stack:
                    node = stack.pop()
                    for nr, nc in iter_neighbors(grid, rows, cols, node):
                        if not seen[nr][nc]:
                            seen[nr][nc] = True
                            stack.append((nr, nc))
    return count
