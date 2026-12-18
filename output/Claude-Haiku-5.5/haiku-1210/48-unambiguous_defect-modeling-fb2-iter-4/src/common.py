"""Shared constants, helpers and result types for the maze project.

Conventions used throughout the project:
  * Maze matrices are 2-D numpy arrays of dtype uint8 where 0 is an open
    path cell and 1 is a wall.
  * Coordinates are [row, column] pairs.
"""
from __future__ import annotations

from collections import deque
from dataclasses import dataclass, field
from typing import Iterator, List, Optional, Sequence, Tuple

import numpy as np

WALL = 1
OPEN = 0
DIRECTIONS: Tuple[Tuple[int, int], ...] = ((-1, 0), (1, 0), (0, -1), (0, 1))

Point = Tuple[int, int]


@dataclass
class PathResult:
    """Result of a single search run."""

    path: List[List[int]] = field(default_factory=list)
    nodes_explored: int = 0
    search_time: float = 0.0
    path_length: int = 0

    @property
    def found(self) -> bool:
        """True when a path from start to end was found."""
        return len(self.path) > 0


class Solver:
    """Base class for all pathfinding algorithms."""

    name = "base"

    def solve(self, maze_matrix, start_point, end_point) -> PathResult:
        """Search for a path between two points. Must be overridden."""
        raise NotImplementedError("Solver subclasses must implement solve()")


def validate_maze_matrix(maze_matrix) -> np.ndarray:
    """Validate a maze matrix and return it as a uint8 numpy array.

    Raises:
        ValueError: if the matrix is None, empty, not 2-D, non-numeric,
            or contains values other than 0 and 1.
    """
    if maze_matrix is None:
        raise ValueError("maze matrix must not be None")
    if not isinstance(maze_matrix, (np.ndarray, list, tuple)):
        raise ValueError(
            "maze matrix must be a numpy.ndarray or list, "
            f"got {type(maze_matrix).__name__}"
        )
    try:
        arr = np.asarray(maze_matrix)
    except (ValueError, TypeError) as exc:
        raise ValueError(f"maze matrix could not be converted to an array: {exc}") from exc
    if arr.size == 0:
        raise ValueError("maze matrix is empty")
    if arr.ndim != 2:
        raise ValueError(f"maze matrix must be 2-dimensional, got {arr.ndim} dimensions")
    if arr.dtype == np.bool_:
        arr = arr.astype(np.uint8)
    elif not (np.issubdtype(arr.dtype, np.integer) or np.issubdtype(arr.dtype, np.floating)):
        raise ValueError(f"maze matrix must contain numeric values, got dtype {arr.dtype}")
    values = np.unique(arr)
    if not np.all(np.isin(values, [0, 1])):
        raise ValueError("maze matrix may only contain 0 (path) and 1 (wall) values")
    return arr.astype(np.uint8)


def parse_point(point, shape: Optional[Tuple[int, int]] = None, name: str = "point") -> Point:
    """Convert a [row, col] coordinate into a tuple of Python ints.

    Raises:
        ValueError: if the point is malformed, non-integer or out of bounds.
    """
    if point is None:
        raise ValueError(f"{name} must not be None")
    if isinstance(point, np.ndarray):
        point = point.tolist()
    if not isinstance(point, (list, tuple)) or len(point) != 2:
        raise ValueError(f"{name} must be a [row, col] pair, got {point!r}")
    coords = []
    for value in point:
        if isinstance(value, bool) or not isinstance(value, (int, np.integer)):
            raise ValueError(f"{name} coordinates must be integers, got {value!r}")
        coords.append(int(value))
    row, col = coords
    if shape is not None:
        rows, cols = shape
        if not (0 <= row < rows and 0 <= col < cols):
            raise ValueError(
                f"{name} {[row, col]} is out of bounds for maze of shape {(rows, cols)}"
            )
    return (row, col)


def prepare_search(maze_matrix, start_point, end_point):
    """Validate maze and endpoints for a search.

    Returns:
        (maze, start, end) where maze is a uint8 array and start/end are tuples.

    Raises:
        ValueError: on any invalid input.
    """
    maze = validate_maze_matrix(maze_matrix)
    start = parse_point(start_point, maze.shape, "start point")
    end = parse_point(end_point, maze.shape, "end point")
    if maze[start] == WALL:
        raise ValueError(f"start point {list(start)} is a wall")
    if maze[end] == WALL:
        raise ValueError(f"end point {list(end)} is a wall")
    return maze, start, end


def open_neighbors(maze: np.ndarray, node: Point) -> Iterator[Point]:
    """Yield the open orthogonal neighbours of a node."""
    row, col = node
    rows, cols = maze.shape
    for d_row, d_col in DIRECTIONS:
        n_row, n_col = row + d_row, col + d_col
        if 0 <= n_row < rows and 0 <= n_col < cols and maze[n_row, n_col] == OPEN:
            yield (n_row, n_col)


def reconstruct_path(parent: dict, end: Point) -> List[List[int]]:
    """Rebuild a [row, col] path list from a parent map."""
    path: List[List[int]] = []
    node: Optional[Point] = end
    while node is not None:
        path.append([int(node[0]), int(node[1])])
        node = parent[node]
    path.reverse()
    return path


def bfs_distances(maze: np.ndarray, start: Point) -> np.ndarray:
    """Return a grid of shortest step distances from start (-1 if unreachable)."""
    dist = np.full(maze.shape, -1, dtype=np.int64)
    dist[start] = 0
    queue = deque([start])
    while queue:
        node = queue.popleft()
        for nb in open_neighbors(maze, node):
            if dist[nb] < 0:
                dist[nb] = dist[node] + 1
                queue.append(nb)
    return dist


def count_regions(maze: np.ndarray) -> int:
    """Count the number of connected regions formed by open cells."""
    visited = np.zeros(maze.shape, dtype=bool)
    regions = 0
    for row, col in np.argwhere(maze == OPEN):
        node = (int(row), int(col))
        if visited[node]:
            continue
        regions += 1
        visited[node] = True
        stack = [node]
        while stack:
            current = stack.pop()
            for nb in open_neighbors(maze, current):
                if not visited[nb]:
                    visited[nb] = True
                    stack.append(nb)
    return regions


def is_connected(maze: np.ndarray) -> bool:
    """True when all open cells form a single connected region."""
    return count_regions(maze) <= 1
