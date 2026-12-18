"""Shared grid helpers and result types for generators, solvers and validators.

Coordinates are always [row, column] lists of Python ints.
"""
from __future__ import annotations

from collections import deque
from dataclasses import dataclass
from typing import Dict, List, Optional, Set, Tuple

import numpy as np

from config import PATH_VALUE, WALL_VALUE

DIRECTIONS: Tuple[Tuple[int, int], ...] = ((-1, 0), (1, 0), (0, -1), (0, 1))


@dataclass
class PathResult:
    """Outcome of a single pathfinding run."""

    path: List[List[int]]
    nodes_explored: int
    search_time: float
    path_length: int
    found: bool = True
    visited: Optional[np.ndarray] = None


def check_maze_matrix(maze_matrix) -> np.ndarray:
    """Validate a maze matrix for algorithm use and return it.

    Raises:
        TypeError: If the input is not a numpy array or has a non-integer dtype.
        ValueError: If the matrix is empty, not 2-D, or holds values other than 0/1.
    """
    if not isinstance(maze_matrix, np.ndarray):
        raise TypeError(
            f"maze_matrix must be a numpy.ndarray, got {type(maze_matrix).__name__}"
        )
    if maze_matrix.size == 0:
        raise ValueError("maze_matrix is empty")
    if maze_matrix.ndim != 2:
        raise ValueError(f"maze_matrix must be 2-D, got {maze_matrix.ndim}-D")
    if not np.issubdtype(maze_matrix.dtype, np.integer):
        raise TypeError(
            f"maze_matrix must have an integer dtype (uint8), got {maze_matrix.dtype}"
        )
    if not np.isin(maze_matrix, (PATH_VALUE, WALL_VALUE)).all():
        raise ValueError("maze_matrix may only contain 0 (path) and 1 (wall)")
    return maze_matrix


def normalize_point(point, name: str = "point") -> List[int]:
    """Convert a [row, column] pair into a list of two Python ints.

    Raises:
        ValueError: If the point is None or not a pair.
        TypeError: If the coordinates are not integers.
    """
    if point is None:
        raise ValueError(f"{name} must not be None")
    if isinstance(point, np.ndarray):
        point = point.tolist()
    if not isinstance(point, (list, tuple)) or len(point) != 2:
        raise ValueError(f"{name} must be a [row, column] pair, got {point!r}")
    coords: List[int] = []
    for value in point:
        if isinstance(value, bool) or not isinstance(value, (int, np.integer)):
            raise TypeError(f"{name} coordinates must be integers, got {point!r}")
        coords.append(int(value))
    return coords


def check_point_on_path(maze: np.ndarray, point, name: str = "point") -> List[int]:
    """Normalize a point and verify it is inside the maze and on an open cell.

    Raises:
        ValueError: If the point is malformed, out of bounds, or a wall.
    """
    coords = normalize_point(point, name)
    rows, cols = maze.shape
    if not (0 <= coords[0] < rows and 0 <= coords[1] < cols):
        raise ValueError(
            f"{name} {coords} is out of bounds for maze of shape {(rows, cols)}"
        )
    if int(maze[coords[0], coords[1]]) != PATH_VALUE:
        raise ValueError(f"{name} {coords} is a wall, not a path cell")
    return coords


def open_neighbors(maze: np.ndarray, row: int, col: int) -> List[Tuple[int, int]]:
    """Return the in-bounds open (value 0) orthogonal neighbours of a cell."""
    rows, cols = maze.shape
    result: List[Tuple[int, int]] = []
    for d_row, d_col in DIRECTIONS:
        n_row, n_col = row + d_row, col + d_col
        if 0 <= n_row < rows and 0 <= n_col < cols and maze[n_row, n_col] == PATH_VALUE:
            result.append((n_row, n_col))
    return result


def reconstruct_path(
    parent: Dict[Tuple[int, int], Tuple[int, int]],
    start: Tuple[int, int],
    end: Tuple[int, int],
) -> List[List[int]]:
    """Rebuild the start-to-end path from a parent map."""
    path = [[end[0], end[1]]]
    current = end
    while current != start:
        current = parent[current]
        path.append([current[0], current[1]])
    path.reverse()
    return path


def bfs_distances(
    maze: np.ndarray, start
) -> Tuple[Dict[Tuple[int, int], int], List[Tuple[int, int]]]:
    """Breadth-first distances (in steps) from start over open cells.

    Returns:
        A tuple (distance map, BFS discovery order).
    """
    origin = (int(start[0]), int(start[1]))
    dist: Dict[Tuple[int, int], int] = {origin: 0}
    order: List[Tuple[int, int]] = [origin]
    queue = deque([origin])
    while queue:
        node = queue.popleft()
        for neighbour in open_neighbors(maze, node[0], node[1]):
            if neighbour not in dist:
                dist[neighbour] = dist[node] + 1
                order.append(neighbour)
                queue.append(neighbour)
    return dist, order


def reachable_cells(maze: np.ndarray, start) -> Set[Tuple[int, int]]:
    """Return the set of open cells reachable from start."""
    dist, _ = bfs_distances(maze, start)
    return set(dist)


def farthest_open_cell(maze: np.ndarray, start) -> List[int]:
    """Return the reachable open cell farthest (in steps) from start."""
    _, order = bfs_distances(maze, start)
    return [order[-1][0], order[-1][1]]


def count_open_regions(maze: np.ndarray) -> int:
    """Count the number of connected regions formed by open cells."""
    rows, cols = maze.shape
    seen = np.zeros((rows, cols), dtype=bool)
    regions = 0
    for row in range(rows):
        for col in range(cols):
            if maze[row, col] == PATH_VALUE and not seen[row, col]:
                regions += 1
                dist, _ = bfs_distances(maze, (row, col))
                for r_pos, c_pos in dist:
                    seen[r_pos, c_pos] = True
    return regions
