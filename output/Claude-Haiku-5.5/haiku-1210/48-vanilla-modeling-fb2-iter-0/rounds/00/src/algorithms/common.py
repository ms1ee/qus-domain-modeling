"""Shared helpers for maze generation, solving and validation."""

from collections import deque

import numpy as np

DIRECTIONS = ((-1, 0), (1, 0), (0, -1), (0, 1))


def validate_size(size):
    """Validate a maze size and return it as int."""
    if isinstance(size, (bool, np.bool_)) or not isinstance(size, (int, np.integer)):
        raise TypeError(f"size must be an integer, got {type(size).__name__}")
    if size < 1:
        raise ValueError(f"size must be a positive integer, got {size}")
    return int(size)


def normalize_point(point, name="point"):
    """Convert a [row, column] point into a list of two Python ints."""
    if point is None:
        raise ValueError(f"{name} must not be None")
    if isinstance(point, (str, bytes)):
        raise TypeError(f"{name} must be a [row, column] sequence, got a string")
    try:
        values = list(point)
    except TypeError as exc:
        raise TypeError(f"{name} must be a [row, column] sequence") from exc
    if len(values) != 2:
        raise ValueError(f"{name} must contain exactly two values [row, column], got {len(values)}")
    result = []
    for value in values:
        if isinstance(value, (bool, np.bool_)) or not isinstance(value, (int, np.integer)):
            raise TypeError(f"{name} coordinates must be integers, got {value!r}")
        result.append(int(value))
    return result


def ensure_maze_array(maze_matrix):
    """Validate that the input is a non-empty 2D binary numeric matrix.

    Returns the matrix as a numpy array (bool input is converted to uint8).
    """
    if maze_matrix is None:
        raise ValueError("maze_matrix must not be None")
    if isinstance(maze_matrix, np.ndarray):
        arr = maze_matrix
    else:
        try:
            arr = np.asarray(maze_matrix)
        except Exception as exc:  # noqa: BLE001
            raise TypeError(f"maze_matrix cannot be converted to an array: {exc}") from exc
    if arr.size == 0:
        raise ValueError("maze_matrix is empty")
    if arr.dtype == np.bool_:
        arr = arr.astype(np.uint8)
    if not np.issubdtype(arr.dtype, np.number):
        raise TypeError(f"maze_matrix must contain numeric values, got dtype {arr.dtype}")
    if arr.ndim != 2:
        raise ValueError(f"maze_matrix must be 2-dimensional, got {arr.ndim} dimensions")
    if not np.isin(arr, [0, 1]).all():
        raise ValueError("maze_matrix may only contain 0 (path) and 1 (wall) values")
    return arr


def check_point(maze, point, name="point"):
    """Validate that a point is inside the maze and is an open path cell."""
    p = normalize_point(point, name)
    rows, cols = maze.shape
    if not (0 <= p[0] < rows and 0 <= p[1] < cols):
        raise ValueError(f"{name} {p} is out of bounds for maze of shape {maze.shape}")
    if maze[p[0], p[1]] != 0:
        raise ValueError(f"{name} {p} is a wall (value 1), not a path cell")
    return p


def open_neighbors(maze, node):
    """Return orthogonal neighbours of node that are open path cells."""
    r, c = node
    rows, cols = maze.shape
    result = []
    for dr, dc in DIRECTIONS:
        nr, nc = r + dr, c + dc
        if 0 <= nr < rows and 0 <= nc < cols and maze[nr, nc] == 0:
            result.append((nr, nc))
    return result


def has_open_neighbor(maze, node):
    """Return True if node has at least one open orthogonal neighbour."""
    return len(open_neighbors(maze, node)) > 0


def reconstruct_path(parent, start, end):
    """Rebuild the path start -> end from a parent map."""
    if start == end:
        return [start]
    if end not in parent:
        return []
    path = [end]
    current = end
    while current != start:
        current = parent[current]
        path.append(current)
    path.reverse()
    return path


def build_search_result(path, explored, elapsed):
    """Create the standard search result dictionary."""
    return {
        "found": len(path) > 0,
        "path": [[int(r), int(c)] for r, c in path],
        "nodes_explored": int(explored),
        "search_time": float(elapsed),
        "path_length": len(path),
    }


def bfs_distance_map(maze, start):
    """Compute BFS step distances from start; unreachable cells are -1."""
    dist = np.full(maze.shape, -1, dtype=np.int64)
    s = (int(start[0]), int(start[1]))
    dist[s] = 0
    queue = deque([s])
    while queue:
        current = queue.popleft()
        for nb in open_neighbors(maze, current):
            if dist[nb] == -1:
                dist[nb] = dist[current] + 1
                queue.append(nb)
    return dist


def count_open_components(maze):
    """Count connected regions of open path cells."""
    rows, cols = maze.shape
    seen = np.zeros((rows, cols), dtype=bool)
    count = 0
    for r in range(rows):
        for c in range(cols):
            if maze[r, c] == 0 and not seen[r, c]:
                count += 1
                seen[r, c] = True
                queue = deque([(r, c)])
                while queue:
                    current = queue.popleft()
                    for nb in open_neighbors(maze, current):
                        if not seen[nb]:
                            seen[nb] = True
                            queue.append(nb)
    return count
