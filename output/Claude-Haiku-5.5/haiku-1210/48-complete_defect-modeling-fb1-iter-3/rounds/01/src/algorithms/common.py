"""Shared helpers for maze generation and search algorithms.

Conventions:
    * Every coordinate is a [row, column] pair.
    * Maze matrices use 0 for an open passage and 1 for a wall.
"""
from __future__ import annotations

from collections import deque
from dataclasses import dataclass, field
from typing import Deque, List, Set, Tuple

import numpy as np

Coordinate = Tuple[int, int]
NEIGHBOR_OFFSETS: Tuple[Coordinate, ...] = ((-1, 0), (1, 0), (0, -1), (0, 1))
OPEN_CELL = 0
WALL_CELL = 1


@dataclass
class SearchResult:
    """Result of a pathfinding run."""

    path: List[List[int]] = field(default_factory=list)
    nodes_explored: int = 0
    search_time: float = 0.0
    path_length: int = 0
    found: bool = False

    def to_dict(self) -> dict:
        """Convert the result to the public dictionary format."""
        return {
            "found_solution": bool(self.found),
            "path": self.path,
            "explored_nodes_count": int(self.nodes_explored),
            "path_length": int(self.path_length),
            "search_time": float(self.search_time),
        }


def to_coordinate(point, name: str = "point") -> Coordinate:
    """Convert a [row, column] point into a tuple of Python ints.

    Raises:
        TypeError: if the point is not a length-2 list/tuple/array of integers.
    """
    if isinstance(point, np.ndarray):
        point = point.tolist()
    if not isinstance(point, (list, tuple)) or len(point) != 2:
        raise TypeError(
            f"{name} must be a list or tuple of two integers [row, column]"
        )
    values: List[int] = []
    for value in point:
        if isinstance(value, bool) or not isinstance(value, (int, np.integer)):
            raise TypeError(
                f"{name} must contain only integers, got {type(value).__name__}"
            )
        values.append(int(value))
    return values[0], values[1]


def check_cell_grid(rows, cols, start_cell) -> None:
    """Validate dimensions and start cell for cell-grid generators.

    Raises:
        TypeError: if dimensions or start cell are not integers.
        ValueError: if dimensions are not positive odd numbers or the
            start cell is outside the cell grid.
    """
    for name, value in (("rows", rows), ("cols", cols)):
        if isinstance(value, bool) or not isinstance(value, (int, np.integer)):
            raise TypeError(f"{name} must be an integer")
        if value <= 0 or value % 2 == 0:
            raise ValueError(f"{name} must be a positive odd integer, got {value}")
    if not isinstance(start_cell, (list, tuple)) or len(start_cell) != 2:
        raise TypeError("start_cell must be a (row, column) pair")
    sr, sc = start_cell
    cell_rows = (int(rows) + 1) // 2
    cell_cols = (int(cols) + 1) // 2
    if not (0 <= sr < cell_rows and 0 <= sc < cell_cols):
        raise ValueError(
            f"start_cell {[sr, sc]} is outside the cell grid of size ({cell_rows}, {cell_cols})"
        )


def as_maze(maze_matrix) -> np.ndarray:
    """Return the maze as a numpy array."""
    return np.asarray(maze_matrix)


def check_endpoints(maze: np.ndarray, start_point, end_point) -> Tuple[Coordinate, Coordinate]:
    """Validate start and end points against a maze.

    Raises:
        TypeError: if a point has an invalid type.
        ValueError: if a point is out of bounds or lies on a wall.
    """
    start = to_coordinate(start_point, "start_point")
    end = to_coordinate(end_point, "end_point")
    rows, cols = maze.shape
    for name, coord in (("start_point", start), ("end_point", end)):
        r, c = coord
        if not (0 <= r < rows and 0 <= c < cols):
            raise ValueError(
                f"{name} {list(coord)} is out of bounds for maze of shape ({rows}, {cols})"
            )
        if int(maze[r, c]) != OPEN_CELL:
            raise ValueError(f"{name} {list(coord)} is a wall cell")
    return start, end


def in_bounds(maze: np.ndarray, r: int, c: int) -> bool:
    """Return True if (r, c) lies inside the maze."""
    return 0 <= r < maze.shape[0] and 0 <= c < maze.shape[1]


def is_open(maze: np.ndarray, r: int, c: int) -> bool:
    """Return True if (r, c) is inside the maze and is an open passage."""
    return in_bounds(maze, r, c) and int(maze[r, c]) == OPEN_CELL


def open_neighbors(maze: np.ndarray, node: Coordinate) -> List[Coordinate]:
    """Return the 4-connected open neighbours of a node."""
    r, c = node
    result: List[Coordinate] = []
    for dr, dc in NEIGHBOR_OFFSETS:
        nr, nc = r + dr, c + dc
        if is_open(maze, nr, nc):
            result.append((nr, nc))
    return result


def build_path(parents: dict, end: Coordinate) -> List[List[int]]:
    """Reconstruct a [row, column] path from a parent map."""
    path: List[List[int]] = []
    node = end
    while node is not None:
        path.append([int(node[0]), int(node[1])])
        node = parents.get(node)
    path.reverse()
    return path


def reachable_cells(maze: np.ndarray, start: Coordinate) -> Set[Coordinate]:
    """Return all open cells reachable from start (BFS flood fill)."""
    visited: Set[Coordinate] = {start}
    queue: Deque[Coordinate] = deque([start])
    while queue:
        node = queue.popleft()
        for nb in open_neighbors(maze, node):
            if nb not in visited:
                visited.add(nb)
                queue.append(nb)
    return visited


def count_open_cells(maze: np.ndarray) -> int:
    """Return the number of open passages in the maze."""
    return int(np.count_nonzero(maze == OPEN_CELL))


def is_fully_connected(maze: np.ndarray) -> bool:
    """Return True if every open cell is reachable from every other open cell."""
    total = count_open_cells(maze)
    if total == 0:
        return True
    first = np.argwhere(maze == OPEN_CELL)[0]
    start = (int(first[0]), int(first[1]))
    return len(reachable_cells(maze, start)) == total
