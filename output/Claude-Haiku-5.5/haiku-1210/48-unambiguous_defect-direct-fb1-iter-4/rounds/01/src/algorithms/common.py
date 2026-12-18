"""Shared helpers used by generators, solvers, validators and analysis code."""

import re
from collections import deque

import numpy as np

from config import DIRECTIONS, MAX_MAZE_SIZE, MIN_MAZE_SIZE, PATH, WALL

# Alternative spellings accepted for algorithm names (after stripping non-letters).
_ALGORITHM_ALIASES = {
    "a": "astar",
    "astar": "astar",
    "adstar": "astar",
    "depthfirst": "dfs",
    "depthfirstsearch": "dfs",
    "dfs": "dfs",
    "breadthfirst": "bfs",
    "breadthfirstsearch": "bfs",
    "bfs": "bfs",
    "prim": "prim",
    "primsalgorithm": "prim",
    "primmaze": "prim",
}


def to_point(value, name="point"):
    """Convert a [row, column] value into a tuple of Python ints.

    Raises TypeError / ValueError with a descriptive message on bad input.
    """
    if value is None:
        raise TypeError(f"{name} must not be None")
    if isinstance(value, (str, bytes, dict)):
        raise TypeError(f"{name} must be a sequence of two integers [row, column]")
    try:
        items = list(value)
    except TypeError as exc:
        raise TypeError(f"{name} must be a sequence of two integers [row, column]") from exc
    if len(items) != 2:
        raise ValueError(
            f"{name} must contain exactly two coordinates [row, column], got {len(items)}"
        )
    result = []
    for item in items:
        if isinstance(item, bool) or not isinstance(item, (int, np.integer)):
            raise TypeError(
                f"{name} coordinates must be integers, got {type(item).__name__}"
            )
        result.append(int(item))
    return (result[0], result[1])


def check_maze(maze_matrix):
    """Validate a maze matrix and return it as a uint8 numpy array (0 = path, 1 = wall).

    Raises TypeError for non-numeric / unconvertible input and ValueError for
    empty, non-2D or out-of-range content.
    """
    if maze_matrix is None:
        raise TypeError("maze_matrix must not be None")
    if isinstance(maze_matrix, (str, bytes)):
        raise TypeError("maze_matrix must be a numpy array or nested list of numbers")
    try:
        maze = np.asarray(maze_matrix)
    except (ValueError, TypeError) as exc:
        raise TypeError(f"maze_matrix cannot be converted to an array: {exc}") from exc
    if maze.size == 0:
        raise ValueError("maze_matrix is empty")
    if maze.ndim != 2:
        raise ValueError(f"maze_matrix must be 2-dimensional, got {maze.ndim} dimension(s)")
    if maze.dtype == np.bool_:
        maze = maze.astype(np.uint8)
    elif not np.issubdtype(maze.dtype, np.number):
        raise TypeError(f"maze_matrix must contain numeric values, got dtype {maze.dtype}")
    invalid = (maze != 0) & (maze != 1)
    if np.any(invalid):
        raise ValueError(
            "maze_matrix may only contain 0 (path) and 1 (wall); found other values"
        )
    return maze.astype(np.uint8)


def resolve_size(size):
    """Return (rows, columns) for an int or a [rows, columns] pair."""
    if isinstance(size, bool):
        raise TypeError("size must be an integer or a pair of integers")
    if isinstance(size, (int, np.integer)):
        dims = (int(size), int(size))
    else:
        dims = to_point(size, "size")
    height, width = dims
    for label, value in (("rows", height), ("columns", width)):
        if value < 0:
            raise ValueError(f"maze size must be positive, got {value} {label}")
        if value < MIN_MAZE_SIZE:
            raise ValueError(
                f"maze size must be at least {MIN_MAZE_SIZE}, got {value} {label}"
            )
        if value > MAX_MAZE_SIZE:
            raise ValueError(
                f"maze size must not exceed {MAX_MAZE_SIZE}, got {value} {label}"
            )
    return height, width


def check_start_in_bounds(point, height, width):
    """Raise ValueError if a point lies outside a height x width grid."""
    if not (0 <= point[0] < height and 0 <= point[1] < width):
        raise ValueError(
            f"start_point {list(point)} is out of bounds for maze of shape {height}x{width}"
        )


def make_wall_grid(height, width):
    """Return a height x width grid filled with walls."""
    return np.ones((height, width), dtype=np.uint8)


def cell_dims(height, width):
    """Number of logical maze cells; cells live at even [row, column] indices."""
    return (height + 1) // 2, (width + 1) // 2


def last_cell(height, width):
    """Coordinates of the bottom-right logical cell (used as default end point)."""
    cell_rows, cell_cols = cell_dims(height, width)
    return (2 * (cell_rows - 1), 2 * (cell_cols - 1))


def open_point(maze, point):
    """Force a point to be open and connect it to the nearest logical cell.

    Walking from the point to the cell lattice only opens passages, so
    connectivity of an already connected maze is preserved.
    """
    row, col = point
    target_row, target_col = row - row % 2, col - col % 2
    maze[row, col] = PATH
    cur_r, cur_c = row, col
    while cur_r != target_row:
        cur_r += -1 if cur_r > target_row else 1
        maze[cur_r, cur_c] = PATH
    while cur_c != target_col:
        cur_c += -1 if cur_c > target_col else 1
        maze[cur_r, cur_c] = PATH


def open_neighbors(maze, point):
    """Return the orthogonal neighbours of point that are open paths."""
    row, col = point
    height, width = maze.shape
    result = []
    for d_row, d_col in DIRECTIONS:
        n_row, n_col = row + d_row, col + d_col
        if 0 <= n_row < height and 0 <= n_col < width and maze[n_row, n_col] == PATH:
            result.append((n_row, n_col))
    return result


def open_neighbor_count(maze, point):
    """Number of open orthogonal neighbours of point."""
    return len(open_neighbors(maze, point))


def count_open(maze):
    """Number of open (path) cells."""
    return int(np.count_nonzero(maze == PATH))


def count_components(maze):
    """Number of 4-connected regions formed by open cells."""
    height, width = maze.shape
    seen = np.zeros((height, width), dtype=bool)
    components = 0
    for row, col in np.argwhere(maze == PATH):
        row, col = int(row), int(col)
        if seen[row, col]:
            continue
        components += 1
        seen[row, col] = True
        queue = deque([(row, col)])
        while queue:
            node = queue.popleft()
            for neighbour in open_neighbors(maze, node):
                if not seen[neighbour]:
                    seen[neighbour] = True
                    queue.append(neighbour)
    return components


def validate_endpoints(maze, start_point, end_point):
    """Convert and validate start/end points against a maze.

    Returns ((row, col), (row, col)). Raises TypeError/ValueError on bad input.
    """
    start = to_point(start_point, "start_point")
    end = to_point(end_point, "end_point")
    height, width = maze.shape
    for name, point in (("start_point", start), ("end_point", end)):
        if not (0 <= point[0] < height and 0 <= point[1] < width):
            raise ValueError(
                f"{name} {list(point)} is out of bounds for maze of shape {height}x{width}"
            )
        if maze[point] != PATH:
            raise ValueError(f"{name} {list(point)} is a wall, not an open cell")
    return start, end


def reconstruct_path(parent, start, end):
    """Rebuild the path start -> end from a parent map. Returns [] if broken."""
    path = [end]
    node = end
    while node != start:
        node = parent.get(node)
        if node is None:
            return []
        path.append(node)
    path.reverse()
    return path


def normalize_algorithm(name, supported):
    """Normalise an algorithm name (case, spaces, '*', '-', '_' are ignored).

    Accepts aliases such as "A*", "a_star", "Depth-First" and maps them to the
    canonical keys in ``supported``. Raises TypeError / ValueError otherwise.
    """
    if not isinstance(name, str):
        raise TypeError("algorithm must be a string")
    compact = re.sub(r"[^a-z]", "", name.strip().lower())
    key = _ALGORITHM_ALIASES.get(compact, compact)
    if key not in supported:
        raise ValueError(
            f"unsupported algorithm '{name}'; supported: {', '.join(supported)}"
        )
    return key
