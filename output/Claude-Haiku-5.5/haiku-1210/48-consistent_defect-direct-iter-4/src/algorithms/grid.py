"""Shared grid helpers for generators, solvers, validator and utilities."""

from collections import deque

import numpy as np

from config import MOVE_DIRECTIONS, PATH_VALUE, WALL_VALUE


def check_maze_matrix(maze_matrix):
    """Validate a maze matrix and return a 2-D uint8 copy.

    Raises:
        ValueError: if the matrix is None, empty, not 2-D, or has values other than 0/1.
        TypeError: if the matrix is not array-like or has a non-integer dtype.
    """
    if maze_matrix is None:
        raise ValueError("maze_matrix must not be None")
    if isinstance(maze_matrix, (list, tuple)):
        try:
            arr = np.asarray(maze_matrix)
        except (ValueError, TypeError) as exc:
            raise TypeError(f"maze_matrix cannot be converted to an array: {exc}") from exc
    elif isinstance(maze_matrix, np.ndarray):
        arr = maze_matrix
    else:
        raise TypeError(
            f"maze_matrix must be a numpy.ndarray or list, got {type(maze_matrix).__name__}"
        )
    if arr.size == 0:
        raise ValueError("maze_matrix is empty")
    if arr.ndim != 2:
        raise ValueError(f"maze_matrix must be 2-dimensional, got {arr.ndim} dimensions")
    if arr.dtype != np.bool_ and not np.issubdtype(arr.dtype, np.integer):
        raise TypeError(f"maze_matrix must have an integer dtype, got {arr.dtype}")
    if np.any((arr != PATH_VALUE) & (arr != WALL_VALUE)):
        raise ValueError("maze_matrix may only contain 0 (path) and 1 (wall) values")
    return arr.astype(np.uint8)


def normalize_point(point, shape, name="point"):
    """Convert a [row, col] point to a list of Python ints after bounds checking."""
    if point is None:
        raise ValueError(f"{name} must not be None")
    try:
        items = list(point)
    except TypeError as exc:
        raise TypeError(f"{name} must be a sequence [row, col]") from exc
    if len(items) != 2:
        raise ValueError(f"{name} must contain exactly two values [row, col]")
    coords = []
    for value in items:
        if isinstance(value, bool) or not isinstance(value, (int, np.integer)):
            raise TypeError(f"{name} coordinates must be integers, got {value!r}")
        coords.append(int(value))
    row, col = coords
    if not (0 <= row < shape[0] and 0 <= col < shape[1]):
        raise ValueError(
            f"{name} {[row, col]} is out of bounds for maze of shape {tuple(shape)}"
        )
    return [row, col]


def iter_neighbors(row, col, shape):
    """Yield the in-bounds four-connected neighbours of (row, col)."""
    for d_row, d_col in MOVE_DIRECTIONS:
        n_row, n_col = row + d_row, col + d_col
        if 0 <= n_row < shape[0] and 0 <= n_col < shape[1]:
            yield n_row, n_col


def open_degree(grid, row, col):
    """Return the number of open (path) neighbours of a cell."""
    return sum(
        1
        for n_row, n_col in iter_neighbors(row, col, grid.shape)
        if grid[n_row, n_col] == PATH_VALUE
    )


def reconstruct_path(parent, end):
    """Rebuild a start-to-end list of [row, col] from a parent dictionary."""
    path = []
    node = end
    while node is not None:
        path.append([node[0], node[1]])
        node = parent[node]
    path.reverse()
    return path


def make_search_result(found, path, explored, search_time, error=None):
    """Build the standard search result dictionary."""
    return {
        "found_solution": bool(found),
        "path": path,
        "explored_nodes_count": int(explored),
        "path_length": len(path),
        "search_time": float(search_time),
        "error": error,
    }


def prepare_search(maze_matrix, start_point, end_point):
    """Validate inputs of a pathfinding call and return (grid, start, end)."""
    grid = check_maze_matrix(maze_matrix)
    start = normalize_point(start_point, grid.shape, "start_point")
    end = normalize_point(end_point, grid.shape, "end_point")
    return grid, start, end


def blocked_endpoint_error(grid, start, end):
    """Return an error message if start or end lies on a wall, otherwise None."""
    if grid[start[0], start[1]] != PATH_VALUE:
        return f"start point {start} lies on a wall"
    if grid[end[0], end[1]] != PATH_VALUE:
        return f"end point {end} lies on a wall"
    return None


def reachable(grid, start, end):
    """Return True if end can be reached from start through path cells."""
    start_t = (int(start[0]), int(start[1]))
    end_t = (int(end[0]), int(end[1]))
    if grid[start_t] != PATH_VALUE or grid[end_t] != PATH_VALUE:
        return False
    seen = {start_t}
    queue = deque([start_t])
    while queue:
        node = queue.popleft()
        if node == end_t:
            return True
        for n_row, n_col in iter_neighbors(node[0], node[1], grid.shape):
            nxt = (n_row, n_col)
            if grid[nxt] == PATH_VALUE and nxt not in seen:
                seen.add(nxt)
                queue.append(nxt)
    return False


def count_open_components(grid):
    """Count connected components formed by path cells."""
    rows, cols = grid.shape
    seen = np.zeros((rows, cols), dtype=bool)
    components = 0
    for row in range(rows):
        for col in range(cols):
            if grid[row, col] != PATH_VALUE or seen[row, col]:
                continue
            components += 1
            seen[row, col] = True
            queue = deque([(row, col)])
            while queue:
                c_row, c_col = queue.popleft()
                for n_row, n_col in iter_neighbors(c_row, c_col, grid.shape):
                    if grid[n_row, n_col] == PATH_VALUE and not seen[n_row, n_col]:
                        seen[n_row, n_col] = True
                        queue.append((n_row, n_col))
    return components


def lattice_layout(rows, cols, start):
    """Compute the cell lattice that aligns with the start point.

    Cells sit at matrix positions (2*i + r0, 2*j + c0), where (r0, c0) is the
    start point modulo 2. This makes the start point itself a cell.

    Returns:
        (r0, c0, cell_rows, cell_cols)
    """
    r0 = start[0] % 2
    c0 = start[1] % 2
    cell_rows = (rows - r0 + 1) // 2
    cell_cols = (cols - c0 + 1) // 2
    return r0, c0, cell_rows, cell_cols


def cell_to_matrix(cell_row, cell_col, r0, c0):
    """Map cell indices to matrix coordinates."""
    return 2 * cell_row + r0, 2 * cell_col + c0
