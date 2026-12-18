"""Shared grid utilities: input validation, neighbourhood queries and graph helpers."""

from collections import deque

import numpy as np

from config import DIRECTIONS, PATH_VALUE, WALL_VALUE


def parse_point(point, name):
    """Convert a [row, col] pair into a tuple of Python ints.

    Raises:
        ValueError: if the point is not a two-element sequence of integers.
    """
    if point is None:
        raise ValueError(f"{name} must not be None")
    if isinstance(point, (str, bytes, dict)):
        raise ValueError(f"{name} must be a [row, col] pair, got {point!r}")
    try:
        items = list(point)
    except TypeError as exc:
        raise ValueError(f"{name} must be a [row, col] pair, got {point!r}") from exc
    if len(items) != 2:
        raise ValueError(f"{name} must contain exactly two coordinates, got {point!r}")
    for value in items:
        if isinstance(value, (bool, np.bool_)) or not isinstance(value, (int, np.integer)):
            raise ValueError(f"{name} coordinates must be integers, got {point!r}")
    return (int(items[0]), int(items[1]))


def check_point_in_bounds(point, shape, name):
    """Raise ValueError when the point lies outside a maze of the given shape."""
    rows, cols = shape
    r, c = point
    if not (0 <= r < rows and 0 <= c < cols):
        raise ValueError(
            f"{name} {list(point)} is out of bounds for a maze of shape {rows}x{cols}"
        )


def to_maze_array(maze_matrix):
    """Validate a maze matrix and return it as a uint8 numpy array.

    Raises:
        ValueError: for None, empty, non-numeric, non-2D or out-of-range input.
    """
    if maze_matrix is None:
        raise ValueError("maze_matrix must not be None")
    if isinstance(maze_matrix, (str, bytes)):
        raise ValueError("maze_matrix must be a numeric matrix, got a string")
    try:
        arr = np.asarray(maze_matrix)
    except Exception as exc:  # numpy raises several exception types for ragged input
        raise ValueError(f"maze_matrix could not be converted to an array: {exc}") from exc
    if arr.size == 0:
        raise ValueError("maze_matrix is empty")
    if arr.dtype == np.bool_:
        arr = arr.astype(np.uint8)
    elif not np.issubdtype(arr.dtype, np.integer):
        raise ValueError(
            f"maze_matrix must contain integer values, got dtype {arr.dtype}"
        )
    if arr.ndim != 2:
        raise ValueError(f"maze_matrix must be 2-dimensional, got {arr.ndim} dimension(s)")
    if not np.all((arr == PATH_VALUE) | (arr == WALL_VALUE)):
        raise ValueError("maze_matrix may only contain 0 (path) and 1 (wall) values")
    return arr.astype(np.uint8)


def open_neighbors(maze, point):
    """Yield the orthogonal neighbours of point that are path cells."""
    rows, cols = maze.shape
    r, c = point
    for dr, dc in DIRECTIONS:
        nr, nc = r + dr, c + dc
        if 0 <= nr < rows and 0 <= nc < cols and maze[nr, nc] == PATH_VALUE:
            yield (nr, nc)


def prepare_problem(maze_matrix, start_point, end_point):
    """Validate a maze and a start/end pair for pathfinding.

    Returns:
        tuple: (uint8 maze array, start tuple, end tuple)
    Raises:
        ValueError: with a descriptive message on any invalid input.
    """
    arr = to_maze_array(maze_matrix)
    start = parse_point(start_point, "start_point")
    end = parse_point(end_point, "end_point")
    check_point_in_bounds(start, arr.shape, "start_point")
    check_point_in_bounds(end, arr.shape, "end_point")
    if arr[start] != PATH_VALUE:
        raise ValueError(f"start_point {list(start)} is a wall cell")
    if arr[end] != PATH_VALUE:
        raise ValueError(f"end_point {list(end)} is a wall cell")
    return arr, start, end


def reconstruct_path(parent, end):
    """Rebuild a start-to-end path from a parent map."""
    path = []
    cur = end
    while cur is not None:
        path.append(cur)
        cur = parent[cur]
    path.reverse()
    return path


def bfs_distances(maze, source):
    """Return a dict mapping each path cell reachable from source to its step distance."""
    dist = {source: 0}
    queue = deque([source])
    while queue:
        cur = queue.popleft()
        for nb in open_neighbors(maze, cur):
            if nb not in dist:
                dist[nb] = dist[cur] + 1
                queue.append(nb)
    return dist


def count_components(maze):
    """Count the number of connected regions formed by path cells."""
    rows, cols = maze.shape
    seen = np.zeros((rows, cols), dtype=bool)
    count = 0
    for r in range(rows):
        for c in range(cols):
            if maze[r, c] == PATH_VALUE and not seen[r, c]:
                count += 1
                for pr, pc in bfs_distances(maze, (r, c)):
                    seen[pr, pc] = True
    return count


def connect_point_to_maze(maze, point):
    """Make the cell at point a path cell connected to the existing maze.

    If the point is already open nothing happens. Otherwise the shortest
    corridor of wall cells leading to the nearest open cell is carved out.
    The array is modified in place.
    """
    r, c = point
    if maze[r, c] == PATH_VALUE:
        return
    if not np.any(maze == PATH_VALUE):
        maze[r, c] = PATH_VALUE
        return
    rows, cols = maze.shape
    parents = {point: None}
    queue = deque([point])
    target = None
    while queue:
        cur = queue.popleft()
        if maze[cur] == PATH_VALUE:
            target = cur
            break
        cr, cc = cur
        for dr, dc in DIRECTIONS:
            nr, nc = cr + dr, cc + dc
            nxt = (nr, nc)
            if 0 <= nr < rows and 0 <= nc < cols and nxt not in parents:
                parents[nxt] = cur
                queue.append(nxt)
    cur = target
    while cur is not None:
        maze[cur] = PATH_VALUE
        cur = parents[cur]
