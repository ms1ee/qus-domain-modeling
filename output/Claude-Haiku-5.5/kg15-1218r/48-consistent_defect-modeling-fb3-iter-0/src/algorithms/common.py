"""Shared helpers for maze generation, solving, validation and analysis.

Conventions:
- Maze matrices are 2-D numpy arrays where 0 denotes a path and 1 denotes a wall.
- Coordinates are [row, column] pairs of Python ints.
"""

import time
from collections import deque

import numpy as np


DIRECTIONS = ((-1, 0), (0, 1), (1, 0), (0, -1))  # top, right, bottom, left
WALL_ATTRIBUTES = ("wall_top", "wall_right", "wall_bottom", "wall_left")
OPPOSITE_DIRECTION = (2, 3, 0, 1)

_ALGORITHM_ALIASES = {
    "dfs": "dfs",
    "bfs": "bfs",
    "astar": "astar",
    "prim": "prim",
}


def normalize_algorithm_name(name):
    """Return a canonical lowercase algorithm name such as 'dfs', 'bfs' or 'astar'.

    Accepts variants like 'A*', 'a_star' or 'A-Star'. Returns the normalized
    string even if unknown; callers must check membership.
    """
    if not isinstance(name, str):
        raise TypeError(f"Algorithm name must be a string, got {type(name).__name__}")
    key = name.strip().lower().replace("*", "star").replace("-", "").replace("_", "").replace(" ", "")
    return _ALGORITHM_ALIASES.get(key, key)


def _as_int(value, name):
    if isinstance(value, bool) or not isinstance(value, (int, np.integer)):
        raise TypeError(f"{name} must be an integer, got {type(value).__name__}")
    return int(value)


def parse_size(size):
    """Parse a maze size into (rows, cols) cell counts.

    size may be a single int (square maze) or a pair (rows, cols).

    Raises:
        TypeError: if size is not an integer or integer pair.
        ValueError: if size is not positive.
    """
    if isinstance(size, (list, tuple)) or (isinstance(size, np.ndarray) and size.ndim == 1):
        if len(size) != 2:
            raise ValueError("size must contain exactly two values (rows, columns)")
        rows = _as_int(size[0], "rows")
        cols = _as_int(size[1], "columns")
    else:
        rows = cols = _as_int(size, "size")
    if rows <= 0 or cols <= 0:
        raise ValueError(f"maze size must be positive, got ({rows}, {cols})")
    return rows, cols


def parse_point(point, name="point"):
    """Parse a [row, column] coordinate into a tuple of Python ints.

    Raises:
        ValueError: if the point is missing, malformed or non-integer.
    """
    if point is None:
        raise ValueError(f"{name} must not be None")
    if isinstance(point, (str, bytes, dict)):
        raise ValueError(f"{name} must be a [row, column] pair, got {point!r}")
    try:
        arr = np.asarray(point)
    except Exception as exc:  # noqa: BLE001 - convert any conversion problem to ValueError
        raise ValueError(f"{name} must be a [row, column] pair, got {point!r}") from exc
    if arr.shape != (2,):
        raise ValueError(f"{name} must be a [row, column] pair, got {point!r}")
    if arr.dtype.kind not in "iu":
        raise ValueError(f"{name} must contain integers, got {point!r}")
    return int(arr[0]), int(arr[1])


def validate_maze_matrix(maze_matrix):
    """Ensure maze_matrix is a non-empty 2-D integer array containing only 0 and 1.

    Returns the matrix unchanged.

    Raises:
        TypeError: for non-ndarray input or non-integer dtype.
        ValueError: for None, empty, wrong dimensionality or invalid values.
    """
    if maze_matrix is None:
        raise ValueError("maze_matrix must not be None")
    if not isinstance(maze_matrix, np.ndarray):
        raise TypeError(f"maze_matrix must be a numpy.ndarray, got {type(maze_matrix).__name__}")
    if maze_matrix.size == 0:
        raise ValueError("maze_matrix must not be empty")
    if maze_matrix.ndim != 2:
        raise ValueError(f"maze_matrix must be 2-dimensional, got {maze_matrix.ndim} dimension(s)")
    if maze_matrix.dtype.kind not in "iu":
        raise TypeError(f"maze_matrix must have an integer dtype, got {maze_matrix.dtype}")
    if np.any((maze_matrix != 0) & (maze_matrix != 1)):
        raise ValueError("maze_matrix may only contain 0 (path) and 1 (wall) values")
    return maze_matrix


def check_point_in_maze(maze, point, name, must_be_path=True):
    """Parse a coordinate and verify it lies inside the maze (and on a path if required)."""
    row, col = parse_point(point, name)
    rows, cols = maze.shape
    if not (0 <= row < rows and 0 <= col < cols):
        raise ValueError(f"{name} {[row, col]} is out of bounds for maze of shape {maze.shape}")
    if must_be_path and maze[row, col] != 0:
        raise ValueError(f"{name} {[row, col]} is a wall (value 1), not a path cell")
    return row, col


def check_search_inputs(maze_matrix, start_point, end_point):
    """Validate maze, start and end for a search.

    Returns:
        tuple (maze, start, end) where start and end are (row, col) tuples.

    Raises:
        TypeError / ValueError with a descriptive message on invalid input.
    """
    maze = validate_maze_matrix(maze_matrix)
    start = check_point_in_maze(maze, start_point, "start_point")
    end = check_point_in_maze(maze, end_point, "end_point")
    return maze, start, end


def snap_to_cell(point, matrix_shape, cell_shape, name="start_point"):
    """Map a matrix coordinate to the cell index of a 2n+1 style maze.

    Matrix coordinate (r, c) belongs to cell (r // 2, c // 2), clamped to the cell grid.
    """
    row, col = parse_point(point, name)
    height, width = matrix_shape
    if not (0 <= row < height and 0 <= col < width):
        raise ValueError(f"{name} {[row, col]} is out of bounds for maze of shape {matrix_shape}")
    return min(row // 2, cell_shape[0] - 1), min(col // 2, cell_shape[1] - 1)


def open_neighbors(grid, row, col):
    """Yield the in-bounds path (value 0) neighbours of (row, col) in a list-of-lists grid."""
    rows = len(grid)
    cols = len(grid[0])
    for d_row, d_col in DIRECTIONS:
        n_row = row + d_row
        n_col = col + d_col
        if 0 <= n_row < rows and 0 <= n_col < cols and grid[n_row][n_col] == 0:
            yield n_row, n_col


def bfs_distances(maze, start):
    """Compute BFS distances from start to every cell.

    Returns a list of lists with -1 for unreachable or wall cells.
    """
    grid = maze.tolist()
    rows, cols = maze.shape
    dist = [[-1] * cols for _ in range(rows)]
    s_row, s_col = start
    dist[s_row][s_col] = 0
    queue = deque([(s_row, s_col)])
    while queue:
        row, col = queue.popleft()
        for n_row, n_col in open_neighbors(grid, row, col):
            if dist[n_row][n_col] < 0:
                dist[n_row][n_col] = dist[row][col] + 1
                queue.append((n_row, n_col))
    return dist


def count_components(maze):
    """Count connected components of path cells (value 0) in the maze."""
    grid = maze.tolist()
    rows, cols = maze.shape
    seen = [[False] * cols for _ in range(rows)]
    count = 0
    for r in range(rows):
        for c in range(cols):
            if grid[r][c] == 0 and not seen[r][c]:
                count += 1
                seen[r][c] = True
                queue = deque([(r, c)])
                while queue:
                    row, col = queue.popleft()
                    for n_row, n_col in open_neighbors(grid, row, col):
                        if not seen[n_row][n_col]:
                            seen[n_row][n_col] = True
                            queue.append((n_row, n_col))
    return count


def build_search_result(found, path, explored, search_time, visit_order, error=None):
    """Build the standard dictionary returned by every pathfinding algorithm.

    path is ordered from end to start.
    """
    return {
        "found_solution": bool(found),
        "path": path,
        "path_length": len(path),
        "explored_nodes_count": int(explored),
        "search_time": float(search_time),
        "visit_order": visit_order,
        "error": error,
    }


def reconstruct_path(parents, start, end):
    """Rebuild the path from end to start using a parent mapping."""
    path = []
    current = end
    while current != start:
        path.append([current[0], current[1]])
        current = parents[current]
    path.append([start[0], start[1]])
    return path


def timer():
    """Return a high-resolution timestamp."""
    return time.perf_counter()
