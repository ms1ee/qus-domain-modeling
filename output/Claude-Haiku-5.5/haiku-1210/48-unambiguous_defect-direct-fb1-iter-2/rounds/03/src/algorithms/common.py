"""Shared helpers for maze generation, solving and validation.

Maze convention: 2-D numpy.ndarray, dtype uint8, 0 = open path, 1 = wall.
Coordinates: [row, column]; tuples internally, lists in returned data.
"""

from collections import deque

import numpy as np

WALL = 1
PATH = 0
MOVES = ((-1, 0), (1, 0), (0, -1), (0, 1))


def make_odd(value):
    """Return value if it is odd, otherwise value + 1."""
    return value if value % 2 == 1 else value + 1


def snap_to_cell(value, size):
    """Clamp a coordinate into the carved cell grid (odd indices in [1, size-2])."""
    value = min(max(int(value), 1), size - 2)
    if value % 2 == 0:
        value += 1
    return value


def normalize_algorithm(algorithm, supported):
    """Normalize an algorithm name (case/whitespace insensitive, 'A*' -> 'astar')."""
    if not isinstance(algorithm, str):
        raise ValueError(f"algorithm must be a string, got {type(algorithm).__name__}")
    name = algorithm.strip().lower().replace("*", "star")
    if name not in supported:
        raise ValueError(
            f"unsupported algorithm '{algorithm}'; supported: {', '.join(sorted(supported))}"
        )
    return name


def as_maze(maze_matrix):
    """Convert input to a validated uint8 maze matrix.

    Raises ValueError with a descriptive message on any format problem.
    """
    if maze_matrix is None:
        raise ValueError("maze_matrix must not be None")
    try:
        arr = np.asarray(maze_matrix)
    except Exception as exc:  # noqa: BLE001 - re-raised with context
        raise ValueError(f"maze_matrix cannot be converted to a numpy array: {exc}") from exc
    if arr.size == 0:
        raise ValueError("maze_matrix is empty")
    if arr.ndim != 2:
        raise ValueError(f"maze_matrix must be 2-dimensional, got {arr.ndim} dimension(s)")
    if arr.dtype == np.bool_:
        arr = arr.astype(np.uint8)
    elif not np.issubdtype(arr.dtype, np.number):
        raise ValueError(f"maze_matrix must contain numeric values, got dtype {arr.dtype}")
    values = np.unique(arr)
    if not np.all(np.isin(values, [0, 1])):
        raise ValueError(
            "maze_matrix may only contain 0 (path) and 1 (wall), found values "
            f"{values[:5].tolist()}"
        )
    return arr.astype(np.uint8)


def to_point(point, shape, name="point"):
    """Validate a [row, col] coordinate against a shape and return a tuple of ints."""
    if point is None:
        raise ValueError(f"{name} must not be None")
    try:
        arr = np.asarray(point)
    except Exception as exc:  # noqa: BLE001
        raise ValueError(f"{name} cannot be interpreted as coordinates: {exc}") from exc
    if arr.shape != (2,) or not np.issubdtype(arr.dtype, np.integer):
        raise ValueError(f"{name} must be two integers [row, column], got {point!r}")
    row, col = int(arr[0]), int(arr[1])
    if not (0 <= row < shape[0] and 0 <= col < shape[1]):
        raise ValueError(
            f"{name} [{row}, {col}] is out of bounds for a maze of shape {tuple(shape)}"
        )
    return row, col


def prepare_inputs(maze_matrix, start_point, end_point):
    """Validate maze and endpoints for solvers. Returns (maze, start, end).

    Raises ValueError if the maze is invalid, the points are out of bounds,
    or either point lies on a wall.
    """
    maze = as_maze(maze_matrix)
    start = to_point(start_point, maze.shape, "start_point")
    end = to_point(end_point, maze.shape, "end_point")
    if maze[start] != PATH:
        raise ValueError(f"start_point {list(start)} is a wall")
    if maze[end] != PATH:
        raise ValueError(f"end_point {list(end)} is a wall")
    return maze, start, end


def is_open(maze, row, col):
    """Return True if (row, col) is inside the maze and is an open path cell."""
    rows, cols = maze.shape
    return 0 <= row < rows and 0 <= col < cols and maze[row, col] == PATH


def neighbors4(maze, row, col):
    """Yield open 4-connected neighbours of (row, col) as (row, col) tuples."""
    rows, cols = maze.shape
    for dr, dc in MOVES:
        nr, nc = row + dr, col + dc
        if 0 <= nr < rows and 0 <= nc < cols and maze[nr, nc] == PATH:
            yield (nr, nc)


def reachable_cells(maze, start):
    """Return the set of open cells reachable from start (BFS)."""
    seen = {start}
    queue = deque([start])
    while queue:
        row, col = queue.popleft()
        for nb in neighbors4(maze, row, col):
            if nb not in seen:
                seen.add(nb)
                queue.append(nb)
    return seen


def reconstruct_path(parent, end):
    """Build the node list from start to end by following parent links."""
    nodes = []
    node = end
    while node is not None:
        nodes.append(node)
        node = parent[node]
    nodes.reverse()
    return nodes


def build_result(found, nodes, explored, elapsed):
    """Build the standard solver result dictionary."""
    path = [[int(r), int(c)] for r, c in nodes] if found else []
    return {
        "found_solution": bool(found),
        "path": path,
        "explored_nodes_count": int(explored),
        "path_length": max(len(path) - 1, 0),
        "search_time": float(elapsed),
    }
