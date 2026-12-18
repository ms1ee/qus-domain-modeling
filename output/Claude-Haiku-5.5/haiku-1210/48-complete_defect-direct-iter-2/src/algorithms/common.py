"""Shared helpers for generators, solvers, validators and analyzers.

Conventions:
    * Maze matrices are 2-D numpy arrays where 0 is an open cell and 1 is a wall.
    * Coordinates are always [row, column]. Internally they are tuples of
      Python ints; results expose them as lists of [row, column].
"""

from collections import deque

import numpy as np

from config import DIRECTIONS, PATH, WALL


def to_point(point, name="point"):
    """Convert a [row, col] sequence into a tuple of Python ints.

    Raises:
        ValueError: if the point is None or does not have exactly two entries.
        TypeError: if the point is not a sequence or its entries are not integers.
    """
    if point is None:
        raise ValueError(f"{name} must not be None")
    if isinstance(point, (str, bytes, dict)):
        raise TypeError(f"{name} must be a [row, column] sequence")
    try:
        seq = list(point)
    except TypeError as exc:
        raise TypeError(
            f"{name} must be a [row, column] sequence, got {type(point).__name__}"
        ) from exc
    if len(seq) != 2:
        raise ValueError(f"{name} must have exactly 2 entries [row, column], got {len(seq)}")
    for value in seq:
        if isinstance(value, (bool, np.bool_)) or not isinstance(value, (int, np.integer)):
            raise TypeError(f"{name} entries must be integers, got {value!r}")
    return (int(seq[0]), int(seq[1]))


def inspect_maze(maze_matrix):
    """Check a maze matrix without raising.

    Returns:
        (array, errors): ``array`` is a uint8 numpy array when the matrix is
        valid, otherwise None. ``errors`` is a list of human-readable messages
        (empty when valid).
    """
    if maze_matrix is None:
        return None, ["maze_matrix must not be None"]
    if isinstance(maze_matrix, np.ndarray):
        arr = maze_matrix
    else:
        try:
            arr = np.asarray(maze_matrix)
        except Exception as exc:  # noqa: BLE001 - report any conversion failure
            return None, [f"maze_matrix cannot be converted to an array: {exc}"]
    if arr.size == 0:
        return None, ["maze_matrix is empty"]
    if arr.ndim != 2:
        return None, [f"maze_matrix must be 2-D, got {arr.ndim}-D"]
    if not (np.issubdtype(arr.dtype, np.integer) or np.issubdtype(arr.dtype, np.bool_)):
        return None, [f"maze_matrix must contain integer values 0/1, got dtype {arr.dtype}"]
    invalid = int(np.count_nonzero(~np.isin(arr, [PATH, WALL])))
    if invalid:
        return None, [
            f"maze_matrix contains {invalid} value(s) other than 0 (path) or 1 (wall)"
        ]
    return arr.astype(np.uint8), []


def as_maze_array(maze_matrix):
    """Return a validated uint8 maze array or raise ValueError with all problems."""
    maze, errors = inspect_maze(maze_matrix)
    if errors:
        raise ValueError("; ".join(errors))
    return maze


def check_point_in_maze(maze, point, name="point"):
    """Validate that ``point`` lies inside ``maze`` and return it as a tuple."""
    r, c = to_point(point, name)
    h, w = maze.shape
    if not (0 <= r < h and 0 <= c < w):
        raise ValueError(
            f"{name} [{r}, {c}] is out of bounds for maze of shape {h}x{w}"
        )
    return (r, c)


def prepare_search(maze_matrix, start_point, end_point):
    """Validate the inputs of a pathfinding call.

    Returns:
        (maze, start, end) with start/end as tuples.

    Raises:
        ValueError / TypeError with a descriptive message.
    """
    maze = as_maze_array(maze_matrix)
    start = check_point_in_maze(maze, start_point, "start_point")
    end = check_point_in_maze(maze, end_point, "end_point")
    if maze[start] == WALL:
        raise ValueError(f"start_point [{start[0]}, {start[1]}] is a wall")
    if maze[end] == WALL:
        raise ValueError(f"end_point [{end[0]}, {end[1]}] is a wall")
    return maze, start, end


def make_result(found, path, explored, search_time, error=None):
    """Build the standard result dictionary returned by every solver."""
    path_list = [[int(p[0]), int(p[1])] for p in path]
    return {
        "found_solution": bool(found),
        "path": path_list,
        "explored_nodes_count": int(explored),
        "path_length": (len(path_list) - 1) if (found and path_list) else 0,
        "search_time": float(search_time),
        "error": error,
    }


def iter_open_neighbors(maze, node):
    """Yield the open four-connected neighbours of ``node``."""
    r, c = node
    h, w = maze.shape
    for dr, dc in DIRECTIONS:
        nr, nc = r + dr, c + dc
        if 0 <= nr < h and 0 <= nc < w and maze[nr, nc] == PATH:
            yield (nr, nc)


def reconstruct_path(parent, end):
    """Rebuild the path from start to ``end`` using a parent mapping."""
    path = []
    node = end
    while node is not None:
        path.append(node)
        node = parent[node]
    path.reverse()
    return path


def bfs_distances(maze, start):
    """Return an int64 array of shortest step counts from ``start`` (-1 if unreachable)."""
    dist = np.full(maze.shape, -1, dtype=np.int64)
    dist[start] = 0
    queue = deque([start])
    while queue:
        current = queue.popleft()
        d = int(dist[current])
        for nb in iter_open_neighbors(maze, current):
            if dist[nb] < 0:
                dist[nb] = d + 1
                queue.append(nb)
    return dist


def farthest_open_cell(maze, start):
    """Return the open cell with the largest BFS distance from ``start``."""
    dist = bfs_distances(maze, start)
    idx = int(np.argmax(dist))
    r, c = np.unravel_index(idx, dist.shape)
    return (int(r), int(c))


def count_components(maze):
    """Count the connected components formed by open cells."""
    h, w = maze.shape
    seen = np.zeros((h, w), dtype=bool)
    count = 0
    for r, c in np.argwhere(maze == PATH):
        r, c = int(r), int(c)
        if seen[r, c]:
            continue
        count += 1
        seen[r, c] = True
        queue = deque([(r, c)])
        while queue:
            current = queue.popleft()
            for nb in iter_open_neighbors(maze, current):
                if not seen[nb]:
                    seen[nb] = True
                    queue.append(nb)
    return count
