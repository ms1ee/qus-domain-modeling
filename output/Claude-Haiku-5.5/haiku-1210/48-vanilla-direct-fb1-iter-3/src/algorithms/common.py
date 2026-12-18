"""Shared grid helpers for maze generation, solving and analysis.

Conventions:
    * Maze matrices are 2-D numpy arrays: 0 = open path, 1 = wall.
    * Coordinates use [row, column] order. Internally tuples of Python ints
      are used; public results convert them to lists.
"""
from __future__ import annotations

from collections import deque
from typing import Dict, Iterator, List, Optional, Sequence, Tuple

import numpy as np

Cell = Tuple[int, int]

# Unit steps in (row, column) order: up, down, left, right.
DIRECTIONS: Tuple[Cell, ...] = ((-1, 0), (1, 0), (0, -1), (0, 1))


def to_cell(point) -> Optional[Cell]:
    """Convert a [row, col] like object into a tuple of Python ints.

    Returns None when the input is not a pair of integers.
    """
    if point is None or isinstance(point, (str, bytes)):
        return None
    try:
        seq = list(point)
    except TypeError:
        return None
    if len(seq) != 2:
        return None
    r, c = seq
    for value in (r, c):
        if isinstance(value, bool) or not isinstance(value, (int, np.integer)):
            return None
    return int(r), int(c)


def in_bounds(maze: np.ndarray, cell: Cell) -> bool:
    """Return True when the cell lies inside the matrix."""
    r, c = cell
    return 0 <= r < maze.shape[0] and 0 <= c < maze.shape[1]


def open_neighbors(maze: np.ndarray, cell: Cell) -> Iterator[Cell]:
    """Yield the orthogonal neighbours of a cell that are open paths."""
    r, c = cell
    h, w = maze.shape
    for dr, dc in DIRECTIONS:
        nr, nc = r + dr, c + dc
        if 0 <= nr < h and 0 <= nc < w and maze[nr, nc] == 0:
            yield (nr, nc)


def count_open_neighbors(maze: np.ndarray, cell: Cell) -> int:
    """Count the open orthogonal neighbours of a cell."""
    return sum(1 for _ in open_neighbors(maze, cell))


def manhattan(a: Cell, b: Cell) -> int:
    """Manhattan distance between two cells."""
    return abs(a[0] - b[0]) + abs(a[1] - b[1])


def reconstruct_path(parent: Dict[Cell, Optional[Cell]], start: Cell, end: Cell) -> List[List[int]]:
    """Rebuild the start-to-end path from a parent map as [row, col] lists."""
    path: List[List[int]] = []
    node: Optional[Cell] = end
    while node is not None:
        path.append([node[0], node[1]])
        if node == start:
            break
        node = parent[node]
    path.reverse()
    return path


def bfs_distances(maze: np.ndarray, start: Cell) -> Dict[Cell, int]:
    """Breadth-first distances (in steps) from start to every reachable open cell."""
    dist: Dict[Cell, int] = {start: 0}
    queue = deque([start])
    while queue:
        node = queue.popleft()
        for nb in open_neighbors(maze, node):
            if nb not in dist:
                dist[nb] = dist[node] + 1
                queue.append(nb)
    return dist


def count_open_regions(maze: np.ndarray) -> int:
    """Count the number of connected regions formed by open cells."""
    h, w = maze.shape
    seen = np.zeros((h, w), dtype=bool)
    regions = 0
    for r in range(h):
        for c in range(w):
            if maze[r, c] == 0 and not seen[r, c]:
                regions += 1
                for cell in bfs_distances(maze, (r, c)):
                    seen[cell] = True
    return regions


def find_farthest_cell(maze: np.ndarray, start: Cell) -> Cell:
    """Return the open cell with the greatest BFS distance from start."""
    dist = bfs_distances(maze, start)
    return max(dist, key=dist.get)


def cell_indices(dim: int) -> List[int]:
    """Matrix indices that hold maze cells along one dimension (odd indices)."""
    return list(range(1, dim - 1, 2))


def is_cell_index(value: int, dim: int) -> bool:
    """True when value is a cell position along a dimension of length dim."""
    return value % 2 == 1 and 1 <= value <= dim - 2


def snap_to_cell(cell: Sequence[int], shape: Tuple[int, int]) -> Cell:
    """Map a coordinate onto the nearest maze cell position.

    Wall positions (even indices) are moved to a neighbouring cell position.
    """
    snapped: List[int] = []
    for value, dim in zip(cell, shape):
        if is_cell_index(value, dim):
            snapped.append(value)
        elif is_cell_index(value + 1, dim):
            snapped.append(value + 1)
        elif is_cell_index(value - 1, dim):
            snapped.append(value - 1)
        else:
            raise ValueError(f"dimension of length {dim} has no maze cell positions")
    return snapped[0], snapped[1]
