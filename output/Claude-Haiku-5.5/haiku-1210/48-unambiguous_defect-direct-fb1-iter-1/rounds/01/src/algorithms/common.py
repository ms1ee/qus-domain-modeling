"""Shared helpers for maze generation, solving and validation."""

import time
from collections import deque

import numpy as np

from config import MIN_MAZE_SIZE, MAX_MAZE_SIZE

PATH_VALUE = 0
WALL_VALUE = 1
DIRECTIONS = ((-1, 0), (1, 0), (0, -1), (0, 1))


def _is_int(value):
    """Return True for Python or numpy integers that are not booleans."""
    return isinstance(value, (int, np.integer)) and not isinstance(value, (bool, np.bool_))


def normalize_size(size):
    """Convert a size argument into a (rows, cols) tuple of ints.

    Accepts an integer (square maze) or a pair (rows, cols).
    Raises ValueError for negative, too small, too large or malformed sizes.
    """
    if _is_int(size):
        rows = cols = int(size)
    else:
        if isinstance(size, (str, bytes)):
            raise ValueError("size must be an integer or a pair of integers (rows, cols)")
        try:
            values = list(size)
        except TypeError:
            raise ValueError("size must be an integer or a pair of integers (rows, cols)")
        if len(values) != 2 or not all(_is_int(v) for v in values):
            raise ValueError("size must be an integer or a pair of integers (rows, cols)")
        rows, cols = int(values[0]), int(values[1])
    if rows < 0 or cols < 0:
        raise ValueError(f"maze size must not be negative, got {rows}x{cols}")
    if rows < MIN_MAZE_SIZE or cols < MIN_MAZE_SIZE:
        raise ValueError(
            f"maze size must be at least {MIN_MAZE_SIZE}x{MIN_MAZE_SIZE}, got {rows}x{cols}"
        )
    if rows > MAX_MAZE_SIZE or cols > MAX_MAZE_SIZE:
        raise ValueError(
            f"maze size must not exceed {MAX_MAZE_SIZE}x{MAX_MAZE_SIZE}, got {rows}x{cols}"
        )
    return rows, cols


def parse_point(point, name="point"):
    """Convert a [row, col] coordinate into a tuple of Python ints."""
    if point is None:
        raise ValueError(f"{name} must not be None")
    if isinstance(point, (str, bytes)):
        raise ValueError(f"{name} must be a [row, col] pair")
    try:
        values = list(point)
    except TypeError:
        raise ValueError(f"{name} must be a [row, col] pair")
    if len(values) != 2:
        raise ValueError(f"{name} must contain exactly two coordinates, got {len(values)}")
    if not all(_is_int(v) for v in values):
        raise ValueError(f"{name} coordinates must be integers, got {values}")
    return (int(values[0]), int(values[1]))


def check_bounds(point, shape, name="point"):
    """Raise ValueError if the point lies outside the matrix shape."""
    r, c = point
    rows, cols = shape
    if not (0 <= r < rows and 0 <= c < cols):
        raise ValueError(
            f"{name} {[r, c]} is out of bounds for maze of shape {rows}x{cols}"
        )


def check_maze_array(maze_matrix):
    """Validate a maze matrix and return it as a uint8 numpy array.

    Raises ValueError with a descriptive message for None, empty, non-2D,
    non-numeric or non-binary matrices.
    """
    if maze_matrix is None:
        raise ValueError("maze matrix is None")
    try:
        arr = np.asarray(maze_matrix)
    except (ValueError, TypeError) as exc:
        raise ValueError(f"maze matrix cannot be converted to an array: {exc}")
    if arr.size == 0:
        raise ValueError("maze matrix is empty")
    if arr.ndim != 2:
        raise ValueError(f"maze matrix must be 2-dimensional, got {arr.ndim} dimensions")
    if arr.dtype.kind not in "biuf":
        raise ValueError(f"maze matrix must contain numeric values, got dtype {arr.dtype}")
    if not bool(((arr == PATH_VALUE) | (arr == WALL_VALUE)).all()):
        bad = np.unique(arr[(arr != PATH_VALUE) & (arr != WALL_VALUE)])
        raise ValueError(
            f"maze matrix may only contain 0 (path) and 1 (wall); found {bad[:5].tolist()}"
        )
    return arr.astype(np.uint8)


def cell_grid_shape(rows, cols):
    """Return the number of logical cells (cell_rows, cell_cols) for a matrix size."""
    return (rows - 1) // 2, (cols - 1) // 2


def resolve_start(start_point, rows, cols, cell_rows, cell_cols):
    """Validate the requested start coordinate and map it to a logical cell.

    Returns (cell_row, cell_col, matrix_start). matrix_start is the requested
    [row, col] in maze matrix coordinates; build_generation_result guarantees
    that this cell is open in the final maze. cell_row/cell_col is the logical
    cell from which the generator starts carving.
    """
    r, c = parse_point(start_point, "start_point")
    if not (0 <= r < rows and 0 <= c < cols):
        raise ValueError(
            f"start point {[r, c]} is out of bounds for maze of size {rows}x{cols}"
        )
    cell_r = min(max((r - 1) // 2, 0), cell_rows - 1)
    cell_c = min(max((c - 1) // 2, 0), cell_cols - 1)
    return cell_r, cell_c, [r, c]


def open_start_point(maze, start):
    """Ensure the start cell is open by carving an L-shaped corridor to the nearest open cell.

    The carved corridor connects the start to the existing open region, so the
    maze stays connected. Only walls are changed to paths.
    """
    r, c = start
    if maze[r, c] == PATH_VALUE:
        return
    open_cells = np.argwhere(maze == PATH_VALUE)
    dists = np.abs(open_cells[:, 0] - r) + np.abs(open_cells[:, 1] - c)
    tr, tc = open_cells[int(np.argmin(dists))]
    tr, tc = int(tr), int(tc)
    step = 1 if tr >= r else -1
    for x in range(r, tr + step, step):
        maze[x, c] = PATH_VALUE
    step = 1 if tc >= c else -1
    for y in range(c, tc + step, step):
        maze[tr, y] = PATH_VALUE


def build_generation_result(core, rows, cols, start_matrix, algorithm, elapsed):
    """Pad a generated core matrix to the requested size and build the result dict."""
    maze = np.full((rows, cols), WALL_VALUE, dtype=np.uint8)
    h, w = core.shape
    maze[:h, :w] = core
    start = (int(start_matrix[0]), int(start_matrix[1]))
    open_start_point(maze, start)
    end = find_farthest(maze, start)
    return {
        "success": True,
        "error": None,
        "algorithm": algorithm,
        "size": [rows, cols],
        "maze_matrix": maze,
        "start_point": [start[0], start[1]],
        "end_point": end,
        "generation_time": float(elapsed),
    }


def distance_map(maze, start):
    """Return a BFS distance matrix from start; unreachable cells are -1."""
    rows, cols = maze.shape
    dist = np.full((rows, cols), -1, dtype=np.int64)
    dist[start[0], start[1]] = 0
    queue = deque([(start[0], start[1])])
    while queue:
        r, c = queue.popleft()
        for dr, dc in DIRECTIONS:
            nr, nc = r + dr, c + dc
            if 0 <= nr < rows and 0 <= nc < cols and maze[nr, nc] == PATH_VALUE and dist[nr, nc] < 0:
                dist[nr, nc] = dist[r, c] + 1
                queue.append((nr, nc))
    return dist


def find_farthest(maze, start):
    """Return the [row, col] open cell with the greatest BFS distance from start."""
    dist = distance_map(maze, start)
    idx = np.unravel_index(int(np.argmax(dist)), dist.shape)
    return [int(idx[0]), int(idx[1])]


def _flood_fill(maze, start, seen):
    """Mark every open cell connected to start in seen; return the count."""
    rows, cols = maze.shape
    queue = deque([start])
    seen[start] = True
    count = 0
    while queue:
        r, c = queue.popleft()
        count += 1
        for dr, dc in DIRECTIONS:
            nr, nc = r + dr, c + dc
            if 0 <= nr < rows and 0 <= nc < cols and maze[nr, nc] == PATH_VALUE and not seen[nr, nc]:
                seen[nr, nc] = True
                queue.append((nr, nc))
    return count


def count_components(maze):
    """Return the number of connected regions formed by open cells."""
    rows, cols = maze.shape
    seen = np.zeros((rows, cols), dtype=bool)
    components = 0
    for r in range(rows):
        for c in range(cols):
            if maze[r, c] == PATH_VALUE and not seen[r, c]:
                _flood_fill(maze, (r, c), seen)
                components += 1
    return components


def is_connected(maze):
    """Return True if all open cells belong to one connected region."""
    return count_components(maze) <= 1


def prepare_solver_inputs(maze_matrix, start_point, end_point):
    """Validate solver inputs and return (maze, start_tuple, end_tuple)."""
    maze = check_maze_array(maze_matrix)
    start = parse_point(start_point, "start_point")
    end = parse_point(end_point, "end_point")
    check_bounds(start, maze.shape, "start_point")
    check_bounds(end, maze.shape, "end_point")
    if maze[start[0], start[1]] != PATH_VALUE:
        raise ValueError(f"start point {list(start)} is a wall")
    if maze[end[0], end[1]] != PATH_VALUE:
        raise ValueError(f"end point {list(end)} is a wall")
    return maze, start, end


def manhattan(a, b):
    """Manhattan distance between two (row, col) tuples."""
    return abs(a[0] - b[0]) + abs(a[1] - b[1])


def reconstruct_path(parent, end):
    """Rebuild the start-to-end path from a parent dictionary."""
    path = []
    node = end
    while node is not None:
        path.append(node)
        node = parent[node]
    path.reverse()
    return path


def make_solver_result(algorithm, path, explored, started):
    """Build the standard solver result dictionary."""
    elapsed = time.perf_counter() - started
    found = len(path) > 0
    return {
        "success": True,
        "error": None,
        "algorithm": algorithm,
        "found_solution": found,
        "path": [[int(p[0]), int(p[1])] for p in path],
        "explored_nodes_count": int(explored),
        "path_length": max(len(path) - 1, 0),
        "search_time": float(elapsed),
    }


def make_error_solver_result(algorithm, message):
    """Build a solver result dictionary describing a failure."""
    return {
        "success": False,
        "error": message,
        "algorithm": algorithm,
        "found_solution": False,
        "path": [],
        "explored_nodes_count": 0,
        "path_length": 0,
        "search_time": 0.0,
    }
