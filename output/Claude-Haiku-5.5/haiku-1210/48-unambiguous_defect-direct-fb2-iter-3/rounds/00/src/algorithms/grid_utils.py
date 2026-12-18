"""Shared grid helpers used by generators, solvers, validators and analyzers.

Conventions:
    * Maze matrices are 2-D arrays where 0 is an open path and 1 is a wall.
    * Coordinates are [row, column] pairs of Python ints.
    * Generated mazes place cells at odd (row, column) positions.
"""

from collections import deque
from typing import List, Sequence, Tuple

import numpy as np

from config import MAX_MAZE_SIZE, MIN_MAZE_SIZE, PATH, WALL

# Up, down, left, right.
DIRECTIONS: Tuple[Tuple[int, int], ...] = ((-1, 0), (1, 0), (0, -1), (0, 1))


def normalize_size(size) -> Tuple[int, int]:
    """Convert a size argument into a (rows, cols) tuple of ints.

    Args:
        size: An int (square maze) or a (rows, cols) pair.

    Returns:
        Tuple (rows, cols).

    Raises:
        ValueError: If the size is not integer-valued, is negative or too
            small, or exceeds the maximum supported size.
    """
    if isinstance(size, (tuple, list, np.ndarray)):
        try:
            count = len(size)
        except TypeError:
            count = -1
        if count != 2:
            raise ValueError("size must be an integer or a (rows, cols) pair")
        dims = list(size)
    else:
        dims = [size, size]

    values = []
    for dim in dims:
        if isinstance(dim, bool) or not isinstance(dim, (int, np.integer)):
            raise ValueError(
                f"maze size must be an integer, got {type(dim).__name__}"
            )
        values.append(int(dim))

    rows, cols = values
    if rows < MIN_MAZE_SIZE or cols < MIN_MAZE_SIZE:
        raise ValueError(
            f"maze size must be at least {MIN_MAZE_SIZE}x{MIN_MAZE_SIZE}; "
            f"got {rows}x{cols} (negative or too small sizes are not allowed)"
        )
    if rows > MAX_MAZE_SIZE or cols > MAX_MAZE_SIZE:
        raise ValueError(
            f"maze size {rows}x{cols} exceeds the maximum of "
            f"{MAX_MAZE_SIZE}x{MAX_MAZE_SIZE}"
        )
    return rows, cols


def normalize_point(point, shape: Sequence[int]) -> List[int]:
    """Validate a [row, column] point against a maze shape.

    Args:
        point: Any object convertible to a 2-element integer array.
        shape: The (rows, cols) shape of the maze.

    Returns:
        The point as a list [row, column] of Python ints.

    Raises:
        ValueError: If the point is malformed or out of bounds.
    """
    if point is None:
        raise ValueError("point must not be None")
    try:
        arr = np.asarray(point)
    except Exception:
        raise ValueError("point must be a [row, column] pair") from None
    if arr.shape != (2,) or arr.dtype.kind not in "iu":
        raise ValueError(f"point must be an integer [row, column] pair, got {point!r}")
    row, col = int(arr[0]), int(arr[1])
    if not (0 <= row < shape[0] and 0 <= col < shape[1]):
        raise ValueError(
            f"point [{row}, {col}] is out of bounds for maze of shape "
            f"({shape[0]}, {shape[1]})"
        )
    return [row, col]


def _snap_axis(value: int) -> int:
    """Map a coordinate onto the nearest odd (cell) coordinate."""
    if value % 2 == 1:
        return value
    if value - 1 >= 1:
        return value - 1
    return value + 1


def snap_to_cell(point: Sequence[int]) -> List[int]:
    """Snap a validated [row, column] point onto a generator cell position."""
    return [_snap_axis(int(point[0])), _snap_axis(int(point[1]))]


def open_neighbors(grid, row: int, col: int) -> List[Tuple[int, int]]:
    """Return orthogonally adjacent open cells of (row, col).

    Args:
        grid: A list of lists (or indexable 2-D structure) of 0/1 values.
        row: Row index.
        col: Column index.

    Returns:
        List of (row, col) tuples of open neighbours.
    """
    height = len(grid)
    width = len(grid[0])
    result = []
    for d_row, d_col in DIRECTIONS:
        n_row = row + d_row
        n_col = col + d_col
        if 0 <= n_row < height and 0 <= n_col < width and grid[n_row][n_col] == PATH:
            result.append((n_row, n_col))
    return result


def bfs_distances(grid, start: Sequence[int]) -> np.ndarray:
    """Compute BFS step distances from ``start`` to every open cell.

    Unreachable cells and walls hold -1.

    Args:
        grid: List of lists of 0/1 values.
        start: [row, column] of an open cell.

    Returns:
        int32 array of shape (rows, cols).
    """
    height = len(grid)
    width = len(grid[0])
    dist = [[-1] * width for _ in range(height)]
    s_row, s_col = int(start[0]), int(start[1])
    dist[s_row][s_col] = 0
    queue = deque([(s_row, s_col)])
    while queue:
        row, col = queue.popleft()
        for n_row, n_col in open_neighbors(grid, row, col):
            if dist[n_row][n_col] < 0:
                dist[n_row][n_col] = dist[row][col] + 1
                queue.append((n_row, n_col))
    return np.array(dist, dtype=np.int32)


def count_components(maze: np.ndarray) -> int:
    """Count the number of 4-connected regions of open cells."""
    grid = maze.tolist()
    height = len(grid)
    width = len(grid[0])
    seen = [[False] * width for _ in range(height)]
    regions = 0
    for row in range(height):
        for col in range(width):
            if grid[row][col] != PATH or seen[row][col]:
                continue
            regions += 1
            seen[row][col] = True
            stack = [(row, col)]
            while stack:
                cur_row, cur_col = stack.pop()
                for n_row, n_col in open_neighbors(grid, cur_row, cur_col):
                    if not seen[n_row][n_col]:
                        seen[n_row][n_col] = True
                        stack.append((n_row, n_col))
    return regions


def farthest_open_cell(maze: np.ndarray, start: Sequence[int]) -> List[int]:
    """Return the open cell with the greatest BFS distance from ``start``."""
    dist = bfs_distances(maze.tolist(), start)
    index = np.unravel_index(int(np.argmax(dist)), dist.shape)
    return [int(index[0]), int(index[1])]
