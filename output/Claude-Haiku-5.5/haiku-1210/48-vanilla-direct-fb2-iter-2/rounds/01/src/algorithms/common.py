"""Shared helpers for maze generation, validation and search algorithms.

Coordinate convention: every point is a [row, column] pair. Maze matrices are
2-D numpy arrays where 0 denotes a path cell and 1 denotes a wall.
Generated mazes use a cell grid: cell (i, j) lives at matrix position
(2i + 1, 2j + 1), and walls/passages between cells live at odd/even offsets.
"""

from collections import deque

import numpy as np

from config import MIN_MAZE_DIMENSION, MAX_MAZE_DIMENSION

CELL_DIRECTIONS = ((-1, 0), (1, 0), (0, -1), (0, 1))


def normalize_size(size):
    """Convert ``size`` (int or (rows, cols)) into a validated (rows, cols) tuple.

    Raises TypeError for non-integer sizes and ValueError for non-positive or
    out-of-range sizes.
    """
    if isinstance(size, (list, tuple)):
        if len(size) != 2:
            raise ValueError("size must be an integer or a (rows, cols) pair")
        dims = list(size)
    else:
        dims = [size, size]

    values = []
    for dim in dims:
        if isinstance(dim, bool) or not isinstance(dim, (int, np.integer)):
            raise TypeError(f"maze size must be an integer, got {type(dim).__name__}")
        dim = int(dim)
        if dim <= 0:
            raise ValueError(f"maze size must be positive, got {dim}")
        if dim < MIN_MAZE_DIMENSION or dim > MAX_MAZE_DIMENSION:
            raise ValueError(
                f"maze size must be between {MIN_MAZE_DIMENSION} and "
                f"{MAX_MAZE_DIMENSION}, got {dim}"
            )
        values.append(dim)
    return values[0], values[1]


def to_point(point, name="point"):
    """Convert a [row, column] coordinate into a tuple of python ints."""
    if point is None:
        raise ValueError(f"{name} must not be None")
    if isinstance(point, np.ndarray):
        point = point.tolist()
    if not isinstance(point, (list, tuple)) or len(point) != 2:
        raise ValueError(f"{name} must be a [row, column] pair")
    coords = []
    for value in point:
        if isinstance(value, bool) or not isinstance(value, (int, np.integer)):
            raise TypeError(f"{name} coordinates must be integers, got {value!r}")
        coords.append(int(value))
    return coords[0], coords[1]


def _snap_odd(value, limit):
    """Clamp ``value`` into [1, limit - 2] and move it to an odd index."""
    value = min(max(value, 1), limit - 2)
    if value % 2 == 0:
        value -= 1
    return value


def snap_start(point, rows, cols):
    """Map a requested start point onto the nearest passage cell of a generated maze."""
    row, col = to_point(point, "start_point")
    if not (0 <= row < rows and 0 <= col < cols):
        raise ValueError(
            f"start_point {[row, col]} is out of bounds for maze of shape {rows}x{cols}"
        )
    return _snap_odd(row, rows), _snap_odd(col, cols)


def cell_grid_shape(rows, cols):
    """Return the (cell_rows, cell_cols) grid size for a matrix of shape (rows, cols)."""
    return (rows - 1) // 2, (cols - 1) // 2


def check_maze_format(maze_matrix):
    """Return a list of human-readable format errors (empty list means well formed)."""
    if not isinstance(maze_matrix, np.ndarray):
        return [f"maze_matrix must be a numpy.ndarray, got {type(maze_matrix).__name__}"]
    if maze_matrix.size == 0:
        return ["maze_matrix is empty"]
    errors = []
    if maze_matrix.ndim != 2:
        errors.append(f"maze_matrix must be 2-dimensional, got shape {maze_matrix.shape}")
    # 'b' (bool), 'i' (signed int) and 'u' (unsigned int) are accepted; floats,
    # strings and objects are rejected as incorrect data types.
    if maze_matrix.dtype.kind not in "biu":
        errors.append(f"maze_matrix must have an integer data type, got {maze_matrix.dtype}")
    if errors:
        return errors
    invalid = [value for value in np.unique(maze_matrix).tolist() if value not in (0, 1)]
    if invalid:
        errors.append(f"maze_matrix contains values other than 0 and 1: {invalid[:5]}")
    return errors


def check_point(maze, point, name="point"):
    """Validate that ``point`` is inside the maze and on an open cell; return a tuple."""
    row, col = to_point(point, name)
    rows, cols = maze.shape
    if not (0 <= row < rows and 0 <= col < cols):
        raise ValueError(
            f"{name} {[row, col]} is out of bounds for maze of shape {rows}x{cols}"
        )
    if maze[row, col] != 0:
        raise ValueError(f"{name} {[row, col]} is a wall (value 1), not a path cell")
    return row, col


def prepare_search(maze_matrix, start_point, end_point):
    """Validate maze and endpoints for a search; return (maze, start, end) tuples."""
    errors = check_maze_format(maze_matrix)
    if errors:
        raise ValueError("; ".join(errors))
    start = check_point(maze_matrix, start_point, "start_point")
    end = check_point(maze_matrix, end_point, "end_point")
    return maze_matrix, start, end


def open_neighbors(maze, point):
    """Yield the 4-connected open (0) neighbours of ``point`` inside the maze."""
    row, col = point
    rows, cols = maze.shape
    for d_row, d_col in CELL_DIRECTIONS:
        n_row, n_col = row + d_row, col + d_col
        if 0 <= n_row < rows and 0 <= n_col < cols and maze[n_row, n_col] == 0:
            yield n_row, n_col


def bfs_distances(maze, start):
    """Return a dict mapping every open cell reachable from ``start`` to its distance."""
    distances = {start: 0}
    queue = deque([start])
    while queue:
        node = queue.popleft()
        for neighbor in open_neighbors(maze, node):
            if neighbor not in distances:
                distances[neighbor] = distances[node] + 1
                queue.append(neighbor)
    return distances


def farthest_point(maze, start):
    """Return (point, distance) of the reachable open cell farthest from ``start``."""
    distances = bfs_distances(maze, start)
    point = max(distances, key=distances.get)
    return point, distances[point]


def count_components(maze):
    """Return the number of 4-connected regions formed by open (0) cells."""
    grid = (maze == 0).tolist()
    rows = len(grid)
    cols = len(grid[0]) if rows else 0
    visited = [[False] * cols for _ in range(rows)]
    components = 0
    for r in range(rows):
        for c in range(cols):
            if not grid[r][c] or visited[r][c]:
                continue
            components += 1
            visited[r][c] = True
            stack = [(r, c)]
            while stack:
                cr, cc = stack.pop()
                for nr, nc in ((cr - 1, cc), (cr + 1, cc), (cr, cc - 1), (cr, cc + 1)):
                    if 0 <= nr < rows and 0 <= nc < cols and grid[nr][nc] and not visited[nr][nc]:
                        visited[nr][nc] = True
                        stack.append((nr, nc))
    return components


def reconstruct_path(parent, end):
    """Rebuild the [row, col] path from start to ``end`` using a parent map."""
    path = []
    node = end
    while node is not None:
        path.append([node[0], node[1]])
        node = parent[node]
    path.reverse()
    return path


def make_result(found, path, explored, elapsed):
    """Build the standard pathfinding result dictionary."""
    return {
        "found_solution": bool(found),
        "path": path,
        "explored_nodes_count": int(explored),
        "path_length": len(path),
        "search_time": float(elapsed),
        "error": None,
    }
