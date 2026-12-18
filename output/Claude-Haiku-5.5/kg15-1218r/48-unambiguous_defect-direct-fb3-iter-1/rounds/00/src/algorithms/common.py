"""Shared helpers for input validation, grid traversal and result formatting."""

from collections import deque

import numpy as np

NEIGHBOR_OFFSETS = ((-1, 0), (1, 0), (0, -1), (0, 1))


def normalize_point(point, name="point"):
    """Convert a coordinate-like object to a (row, column) tuple of Python ints.

    Raises ValueError with a descriptive message on invalid input.
    """
    if point is None:
        raise ValueError(f"{name} must not be None")
    if isinstance(point, (str, bytes)):
        raise ValueError(f"{name} must be a [row, column] pair, got a string")
    try:
        arr = np.asarray(point)
    except Exception as exc:  # noqa: BLE001 - convert any conversion failure
        raise ValueError(f"{name} cannot be converted to coordinates: {exc}") from exc
    if arr.shape != (2,):
        raise ValueError(
            f"{name} must contain exactly two coordinates [row, column], got shape {arr.shape}"
        )
    if np.issubdtype(arr.dtype, np.integer):
        values = arr.astype(np.int64)
    elif (
        np.issubdtype(arr.dtype, np.floating)
        and np.all(np.isfinite(arr))
        and np.all(arr == np.floor(arr))
    ):
        values = arr.astype(np.int64)
    else:
        raise ValueError(f"{name} coordinates must be integers, got dtype {arr.dtype}")
    return int(values[0]), int(values[1])


def check_in_bounds(point, shape, name="point"):
    """Raise ValueError if the point lies outside a maze of the given shape."""
    row, col = point
    height, width = shape
    if not (0 <= row < height and 0 <= col < width):
        raise ValueError(
            f"{name} {[row, col]} is out of bounds for a maze of shape ({height}, {width})"
        )


def validate_maze_array(maze_matrix):
    """Validate that maze_matrix is a non-empty 2D numeric array containing only 0 and 1.

    Raises ValueError with a descriptive message on failure.
    """
    if not isinstance(maze_matrix, np.ndarray):
        raise ValueError(
            f"maze_matrix must be a numpy.ndarray, got {type(maze_matrix).__name__}"
        )
    if maze_matrix.size == 0:
        raise ValueError("maze_matrix is empty")
    if maze_matrix.ndim != 2:
        raise ValueError(
            f"maze_matrix must be 2-dimensional, got {maze_matrix.ndim} dimensions"
        )
    dtype = maze_matrix.dtype
    if np.issubdtype(dtype, np.complexfloating):
        raise ValueError("maze_matrix must have a real numeric dtype, got complex values")
    if not (np.issubdtype(dtype, np.number) or dtype == np.bool_):
        raise ValueError(f"maze_matrix must have a numeric dtype, got {dtype}")
    invalid = (maze_matrix != 0) & (maze_matrix != 1)
    invalid_count = int(np.count_nonzero(invalid))
    if invalid_count:
        raise ValueError(
            f"maze_matrix may only contain 0 (path) and 1 (wall); "
            f"found {invalid_count} other value(s)"
        )


def prepare_search_inputs(maze_matrix, start_point, end_point):
    """Validate a maze and endpoints for searching.

    Returns (grid, start, end) where grid is a boolean array (True = passable).
    Raises ValueError on invalid input.
    """
    validate_maze_array(maze_matrix)
    grid = np.asarray(maze_matrix) == 0
    start = normalize_point(start_point, "start_point")
    end = normalize_point(end_point, "end_point")
    for name, point in (("start_point", start), ("end_point", end)):
        check_in_bounds(point, grid.shape, name)
        if not grid[point]:
            raise ValueError(
                f"{name} {list(point)} is a wall (value 1); it must be a path cell (value 0)"
            )
    return grid, start, end


def iter_neighbors(grid, node):
    """Yield passable 4-connected neighbours of node in a boolean grid."""
    row, col = node
    height, width = grid.shape
    for d_row, d_col in NEIGHBOR_OFFSETS:
        n_row = row + d_row
        n_col = col + d_col
        if 0 <= n_row < height and 0 <= n_col < width and grid[n_row, n_col]:
            yield (n_row, n_col)


def bfs_distances(grid, start):
    """Breadth-first distances from start.

    Returns (dist, order): dist maps reachable node -> steps, order is the BFS visiting order.
    """
    dist = {start: 0}
    order = []
    queue = deque([start])
    while queue:
        node = queue.popleft()
        order.append(node)
        for neighbour in iter_neighbors(grid, node):
            if neighbour not in dist:
                dist[neighbour] = dist[node] + 1
                queue.append(neighbour)
    return dist, order


def count_components(grid):
    """Count 4-connected components of passable cells in a boolean grid."""
    grid = np.asarray(grid, dtype=bool)
    visited = np.zeros(grid.shape, dtype=bool)
    count = 0
    for row, col in np.argwhere(grid):
        start = (int(row), int(col))
        if visited[start]:
            continue
        count += 1
        visited[start] = True
        stack = [start]
        while stack:
            node = stack.pop()
            for neighbour in iter_neighbors(grid, node):
                if not visited[neighbour]:
                    visited[neighbour] = True
                    stack.append(neighbour)
    return count


def reconstruct_path(parents, end):
    """Build a [row, column] list path from a parent map ending at end."""
    path = []
    node = end
    while node is not None:
        path.append([int(node[0]), int(node[1])])
        node = parents[node]
    path.reverse()
    return path


def build_result(algorithm, found, path, explored, elapsed, error=None):
    """Create the standard search result dictionary.

    path_length is the number of steps (edges) in the path; 0 when no path exists.
    """
    steps = len(path) - 1 if (found and path) else 0
    return {
        "algorithm": algorithm,
        "found_solution": bool(found),
        "path": path,
        "explored_nodes_count": int(explored),
        "path_length": int(steps),
        "search_time": float(elapsed),
        "error": error,
    }


def cell_shape(height, width):
    """Number of logical cells along each axis for a matrix of shape (height, width).

    Logical cells sit at even matrix coordinates; odd coordinates are walls or passages.
    """
    return (height + 1) // 2, (width + 1) // 2


def snap_to_cell(point):
    """Snap a matrix coordinate down to the nearest logical cell (even coordinates)."""
    return (2 * (point[0] // 2), 2 * (point[1] // 2))
