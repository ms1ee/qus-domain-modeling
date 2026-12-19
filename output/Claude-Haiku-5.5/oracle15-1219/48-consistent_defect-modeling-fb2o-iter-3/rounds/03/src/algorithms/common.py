"""Shared helpers and result types for maze generators and solvers.

Conventions (PRD sections 2.1, 2.2):
    * Maze matrices are 2-D numpy arrays with integer values.
    * 0 denotes a passable path cell, 1 denotes a wall.
    * Coordinates are [row, column] pairs.
"""

from __future__ import annotations

import numbers
from collections import deque
from dataclasses import dataclass, field

import numpy as np

PATH_VALUE = 0
WALL_VALUE = 1
DIRECTIONS = ((-1, 0), (1, 0), (0, -1), (0, 1))


@dataclass
class SearchResult:
    """Result returned by every pathfinding algorithm."""

    path: list = field(default_factory=list)
    nodes_explored: int = 0
    search_time: float = 0.0
    path_length: int = 0
    found: bool = False
    visited_order: list = field(default_factory=list)


def ensure_maze(maze_matrix):
    """Validate that the input is a non-empty 2-D integer matrix with values 0/1.

    Raises ValueError with a descriptive message on failure.
    """
    if maze_matrix is None:
        raise ValueError("maze_matrix must not be None")
    if not isinstance(maze_matrix, np.ndarray):
        raise ValueError(
            f"maze_matrix must be a numpy.ndarray, got {type(maze_matrix).__name__}"
        )
    if maze_matrix.size == 0:
        raise ValueError("maze_matrix must not be empty")
    if maze_matrix.ndim != 2:
        raise ValueError(
            f"maze_matrix must be 2-dimensional, got shape {maze_matrix.shape}"
        )
    if not np.issubdtype(maze_matrix.dtype, np.integer):
        raise ValueError(
            f"maze_matrix must have an integer dtype, got {maze_matrix.dtype}"
        )
    if np.any((maze_matrix != PATH_VALUE) & (maze_matrix != WALL_VALUE)):
        raise ValueError("maze_matrix may only contain 0 (path) and 1 (wall) values")
    return maze_matrix


def parse_point(point, shape, name="point"):
    """Convert a [row, column] coordinate into a tuple of ints within bounds.

    Raises ValueError for malformed or out-of-bounds coordinates.
    """
    if point is None:
        raise ValueError(f"{name} must not be None")
    if isinstance(point, (str, bytes)):
        raise ValueError(f"{name} must be a [row, column] pair")
    try:
        seq = list(point)
    except TypeError as exc:
        raise ValueError(f"{name} must be a [row, column] pair") from exc
    if len(seq) != 2:
        raise ValueError(f"{name} must contain exactly two values [row, column]")
    for value in seq:
        if isinstance(value, (bool, np.bool_)) or not isinstance(value, numbers.Integral):
            raise ValueError(f"{name} coordinates must be integers, got {value!r}")
    row, col = int(seq[0]), int(seq[1])
    rows, cols = shape
    if not (0 <= row < rows and 0 <= col < cols):
        raise ValueError(
            f"{name} [{row}, {col}] is out of bounds for maze shape ({rows}, {cols})"
        )
    return (row, col)


def check_endpoints(maze, start, end):
    """Raise ValueError if start or end is a wall."""
    if maze[start[0], start[1]] != PATH_VALUE:
        raise ValueError(f"start_point [{start[0]}, {start[1]}] is a wall")
    if maze[end[0], end[1]] != PATH_VALUE:
        raise ValueError(f"end_point [{end[0]}, {end[1]}] is a wall")


def iter_neighbors(maze, cell):
    """Yield the passable 4-connected neighbours of a cell."""
    rows, cols = maze.shape
    row, col = cell
    for d_row, d_col in DIRECTIONS:
        n_row, n_col = row + d_row, col + d_col
        if 0 <= n_row < rows and 0 <= n_col < cols and maze[n_row, n_col] == PATH_VALUE:
            yield (n_row, n_col)


def to_coord_list(cells):
    """Convert an iterable of (row, col) into a list of [row, col] lists."""
    return [[int(r), int(c)] for r, c in cells]


def reconstruct_path(parent, end):
    """Rebuild a start-to-end list of cells from a parent map."""
    cells = []
    node = end
    while node is not None:
        cells.append(node)
        node = parent[node]
    cells.reverse()
    return cells


def bfs_distances(maze, start):
    """Breadth-first distances from start over passable cells.

    Returns (distance_dict, visit_order_list).
    """
    dist = {start: 0}
    order = [start]
    queue = deque([start])
    while queue:
        node = queue.popleft()
        for nxt in iter_neighbors(maze, node):
            if nxt not in dist:
                dist[nxt] = dist[node] + 1
                queue.append(nxt)
                order.append(nxt)
    return dist, order


def count_components(maze):
    """Count connected components of passable cells."""
    rows, cols = maze.shape
    seen = np.zeros(maze.shape, dtype=bool)
    count = 0
    for row in range(rows):
        for col in range(cols):
            if maze[row, col] == PATH_VALUE and not seen[row, col]:
                count += 1
                _, order = bfs_distances(maze, (row, col))
                for r, c in order:
                    seen[r, c] = True
    return count
