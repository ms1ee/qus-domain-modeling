"""Shared helpers used by generators, solvers, validators and analyzers."""

import numbers
from collections import deque

import numpy as np

# Up, down, left, right as (row, column) offsets.
DIRECTIONS = ((-1, 0), (1, 0), (0, -1), (0, 1))


def ensure_maze(maze_matrix):
    """Validate a maze matrix and return it as a numpy array.

    Raises ValueError with a descriptive message on invalid input.
    """
    if maze_matrix is None:
        raise ValueError("maze_matrix must not be None")
    if isinstance(maze_matrix, (str, bytes, dict)):
        raise ValueError(
            "maze_matrix must be a numpy.ndarray or nested list of integers, "
            f"got {type(maze_matrix).__name__}"
        )
    try:
        arr = np.asarray(maze_matrix)
    except Exception as exc:  # noqa: BLE001 - report any conversion failure
        raise ValueError(f"maze_matrix cannot be converted to an array: {exc}") from exc
    if arr.size == 0:
        raise ValueError("maze_matrix is empty")
    if arr.dtype.kind not in ("b", "i", "u"):
        raise ValueError(
            f"maze_matrix must contain integer values (0/1), got dtype {arr.dtype}"
        )
    if arr.ndim != 2:
        raise ValueError(f"maze_matrix must be 2-dimensional, got {arr.ndim} dimension(s)")
    if np.any((arr != 0) & (arr != 1)):
        raise ValueError("maze_matrix contains values other than 0 and 1")
    return arr


def parse_point(point, shape, name="point"):
    """Convert a [row, column] coordinate into a tuple of ints within bounds."""
    if point is None:
        raise ValueError(f"{name} must not be None")
    if isinstance(point, (str, bytes, dict)):
        raise ValueError(f"{name} must be a [row, column] sequence")
    try:
        seq = list(point)
    except TypeError as exc:
        raise ValueError(f"{name} must be a [row, column] sequence") from exc
    if len(seq) != 2:
        raise ValueError(
            f"{name} must contain exactly two coordinates [row, column], got {len(seq)}"
        )
    for value in seq:
        if isinstance(value, bool) or not isinstance(value, numbers.Integral):
            raise ValueError(f"{name} coordinates must be integers, got {value!r}")
    row, col = int(seq[0]), int(seq[1])
    rows, cols = shape
    if not (0 <= row < rows and 0 <= col < cols):
        raise ValueError(
            f"{name} [{row}, {col}] is out of bounds for maze of shape ({rows}, {cols})"
        )
    return row, col


def prepare_search(maze_matrix, start_point, end_point):
    """Validate inputs for a search.

    Returns (maze, grid, start, end) where grid is a nested list of bools
    (True = open path) for fast traversal.
    """
    maze = ensure_maze(maze_matrix)
    start = parse_point(start_point, maze.shape, "start_point")
    end = parse_point(end_point, maze.shape, "end_point")
    if int(maze[start]) != 0:
        raise ValueError(f"start_point [{start[0]}, {start[1]}] is a wall (value 1)")
    if int(maze[end]) != 0:
        raise ValueError(f"end_point [{end[0]}, {end[1]}] is a wall (value 1)")
    grid = (maze == 0).tolist()
    return maze, grid, start, end


def open_neighbors(grid, node):
    """Yield open (True) orthogonal neighbours of ``node``."""
    rows = len(grid)
    cols = len(grid[0])
    r, c = node
    for dr, dc in DIRECTIONS:
        nr, nc = r + dr, c + dc
        if 0 <= nr < rows and 0 <= nc < cols and grid[nr][nc]:
            yield nr, nc


def bfs_distances(grid, start):
    """Return a dict mapping reachable nodes to shortest step distance.

    Dict insertion order follows BFS order, so distances never decrease along it.
    """
    dist = {start: 0}
    queue = deque([start])
    while queue:
        node = queue.popleft()
        for nb in open_neighbors(grid, node):
            if nb not in dist:
                dist[nb] = dist[node] + 1
                queue.append(nb)
    return dist


def farthest_cell(grid, start):
    """Return the open cell farthest (in steps) from ``start``."""
    dist = bfs_distances(grid, start)
    return list(dist.keys())[-1]


def count_components(grid):
    """Count connected regions of open cells."""
    rows = len(grid)
    cols = len(grid[0]) if rows else 0
    seen = [[False] * cols for _ in range(rows)]
    count = 0
    for r in range(rows):
        for c in range(cols):
            if grid[r][c] and not seen[r][c]:
                count += 1
                seen[r][c] = True
                stack = [(r, c)]
                while stack:
                    node = stack.pop()
                    for nb in open_neighbors(grid, node):
                        if not seen[nb[0]][nb[1]]:
                            seen[nb[0]][nb[1]] = True
                            stack.append(nb)
    return count


def reconstruct_path(parents, end):
    """Rebuild a [row, col] path from a parent map ending at ``end``."""
    path = []
    node = end
    while node is not None:
        path.append([node[0], node[1]])
        node = parents[node]
    path.reverse()
    return path
