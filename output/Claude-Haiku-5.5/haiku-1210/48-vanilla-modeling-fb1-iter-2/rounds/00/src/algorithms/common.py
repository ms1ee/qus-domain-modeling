"""Shared grid utilities used by generators, solvers, validators and analysis tools."""

from collections import deque

import numpy as np

from config import DEFAULT_START_POINT, MAX_MAZE_SIZE, MIN_MAZE_SIZE

# Four-connected moves in order: up, down, left, right.
MOVES = ((-1, 0), (1, 0), (0, -1), (0, 1))


def prepare_maze(maze_matrix):
    """Validate a maze matrix and return a uint8 copy.

    Raises ValueError with a descriptive message for invalid input.
    """
    if maze_matrix is None:
        raise ValueError("maze_matrix must not be None")
    if isinstance(maze_matrix, np.ndarray):
        arr = maze_matrix
    else:
        try:
            arr = np.asarray(maze_matrix)
        except (ValueError, TypeError) as exc:
            raise ValueError(f"maze_matrix cannot be converted to an array: {exc}") from exc
    if arr.size == 0:
        raise ValueError("maze_matrix is empty")
    if arr.ndim != 2:
        raise ValueError(f"maze_matrix must be 2-dimensional, got {arr.ndim} dimensions")
    if arr.dtype.kind not in "biuf":
        raise ValueError(f"maze_matrix must contain numeric values, got dtype {arr.dtype}")
    if not np.isin(arr, (0, 1)).all():
        raise ValueError("maze_matrix may only contain 0 (path) and 1 (wall) values")
    return arr.astype(np.uint8)


def parse_point(point, name, shape):
    """Convert a [row, column] point into an (int, int) tuple within bounds."""
    if point is None:
        raise ValueError(f"{name} must not be None")
    try:
        values = list(point)
    except TypeError as exc:
        raise ValueError(f"{name} must be a [row, column] pair") from exc
    if len(values) != 2:
        raise ValueError(f"{name} must be a [row, column] pair, got {len(values)} values")
    coords = []
    for value in values:
        if isinstance(value, bool) or not isinstance(value, (int, np.integer)):
            raise ValueError(f"{name} coordinates must be integers, got {value!r}")
        coords.append(int(value))
    row, col = coords
    if not (0 <= row < shape[0] and 0 <= col < shape[1]):
        raise ValueError(
            f"{name} {[row, col]} is out of bounds for maze of shape {tuple(shape)}"
        )
    return (row, col)


def prepare_search_inputs(maze_matrix, start_point, end_point):
    """Validate maze and endpoints for search; return (uint8 maze, start, end)."""
    maze = prepare_maze(maze_matrix)
    start = parse_point(start_point, "start_point", maze.shape)
    end = parse_point(end_point, "end_point", maze.shape)
    if maze[start] != 0:
        raise ValueError(f"start_point {list(start)} is a wall")
    if maze[end] != 0:
        raise ValueError(f"end_point {list(end)} is a wall")
    return maze, start, end


def passable_neighbors(maze, node):
    """Return open (value 0) four-connected neighbours of a node in MOVES order."""
    rows, cols = maze.shape
    row, col = node
    result = []
    for dr, dc in MOVES:
        nr, nc = row + dr, col + dc
        if 0 <= nr < rows and 0 <= nc < cols and maze[nr, nc] == 0:
            result.append((nr, nc))
    return result


def reconstruct_path(parents, end):
    """Rebuild the start-to-end node sequence from a parent mapping."""
    path = []
    node = end
    while node is not None:
        path.append(node)
        node = parents[node]
    path.reverse()
    return path


def to_coord_list(path):
    """Convert tuple coordinates to a list of [row, column] lists."""
    return [[int(r), int(c)] for r, c in path]


def make_search_result(path, nodes_explored, search_time):
    """Build the standard solver result dictionary."""
    coords = to_coord_list(path)
    return {
        "path": coords,
        "nodes_explored": int(nodes_explored),
        "search_time": float(search_time),
        "path_length": len(coords),
        "found": bool(coords),
    }


def bfs_reachable(maze, start, end):
    """Return True when end is reachable from start through open cells."""
    seen = np.zeros(maze.shape, dtype=bool)
    seen[start] = True
    queue = deque([start])
    while queue:
        node = queue.popleft()
        if node == end:
            return True
        for nb in passable_neighbors(maze, node):
            if not seen[nb]:
                seen[nb] = True
                queue.append(nb)
    return False


def count_path_regions(maze):
    """Count the number of separate connected regions made of open cells."""
    seen = np.zeros(maze.shape, dtype=bool)
    rows, cols = maze.shape
    regions = 0
    for r in range(rows):
        for c in range(cols):
            if maze[r, c] == 0 and not seen[r, c]:
                regions += 1
                seen[r, c] = True
                queue = deque([(r, c)])
                while queue:
                    node = queue.popleft()
                    for nb in passable_neighbors(maze, node):
                        if not seen[nb]:
                            seen[nb] = True
                            queue.append(nb)
    return regions


def farthest_node(maze, start):
    """Return the open cell that is farthest (in BFS steps) from start."""
    seen = np.zeros(maze.shape, dtype=bool)
    seen[start] = True
    queue = deque([start])
    last = start
    while queue:
        node = queue.popleft()
        last = node
        for nb in passable_neighbors(maze, node):
            if not seen[nb]:
                seen[nb] = True
                queue.append(nb)
    return last


def normalize_size(size):
    """Normalize a size argument into a (rows, cols) tuple of ints."""
    if isinstance(size, (tuple, list)):
        if len(size) != 2:
            raise ValueError("size must be an integer or a (rows, cols) pair")
        dims = list(size)
    else:
        dims = [size, size]
    for dim in dims:
        if isinstance(dim, bool) or not isinstance(dim, (int, np.integer)):
            raise ValueError(f"size must contain integers, got {dim!r}")
    rows, cols = int(dims[0]), int(dims[1])
    if rows < MIN_MAZE_SIZE or cols < MIN_MAZE_SIZE:
        raise ValueError(
            f"maze size must be at least {MIN_MAZE_SIZE} in each dimension; "
            f"got {rows}x{cols} (negative or too small sizes are not allowed)"
        )
    if rows > MAX_MAZE_SIZE or cols > MAX_MAZE_SIZE:
        raise ValueError(f"maze size must not exceed {MAX_MAZE_SIZE}; got {rows}x{cols}")
    return rows, cols


def snap_start(start_point, rows, cols):
    """Validate a start point and snap it onto the cell lattice (even indices).

    Cells of generated mazes live at even row/column indices, so an odd
    coordinate is moved to the cell at or above/left of it.
    """
    if start_point is None:
        start_point = DEFAULT_START_POINT
    row, col = parse_point(start_point, "start_point", (rows, cols))
    return row - row % 2, col - col % 2
