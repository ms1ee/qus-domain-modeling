"""Shared constants, helpers and result types for generators and solvers.

Conventions:
    * Maze matrices are 2D numpy arrays; 0 = open cell, 1 = wall.
    * Coordinates are [row, column] pairs.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Dict, Iterator, List, Sequence, Tuple

import numpy as np

WALL = 1
OPEN = 0
MOVES: Tuple[Tuple[int, int], ...] = ((-1, 0), (1, 0), (0, -1), (0, 1))

Coord = Tuple[int, int]


@dataclass
class PathResult:
    """Result of a single pathfinding run.

    path_length is the number of coordinates in the path (start and end included).
    """

    path: List[List[int]]
    nodes_explored: int
    search_time: float
    path_length: int
    found: bool


@dataclass(frozen=True)
class GridLayout:
    """Geometry of a generated maze.

    size:       side length of the returned square matrix.
    cells:      number of logical cells per side (cells sit at odd indices).
    start_grid: start coordinate in matrix space (always an open cell).
    start_cell: start coordinate in cell space.
    end_grid:   end coordinate in matrix space (bottom-right open cell).
    """

    size: int
    cells: int
    start_grid: Coord
    start_cell: Coord
    end_grid: Coord


def to_coordinate(point, name: str = "point") -> Coord:
    """Convert a [row, column] pair into a tuple of python ints."""
    if isinstance(point, np.ndarray):
        point = point.tolist()
    if not isinstance(point, (list, tuple)) or len(point) != 2:
        raise ValueError(f"{name} must be a [row, column] pair, got {point!r}")
    row, col = point
    for value in (row, col):
        if isinstance(value, bool) or not isinstance(value, (int, np.integer)):
            raise ValueError(f"{name} coordinates must be integers, got {point!r}")
    return int(row), int(col)


def in_bounds(shape: Sequence[int], coord: Coord) -> bool:
    """Return True if coord lies inside a matrix of the given shape."""
    return 0 <= coord[0] < shape[0] and 0 <= coord[1] < shape[1]


def iter_neighbors(shape: Sequence[int], coord: Coord) -> Iterator[Coord]:
    """Yield the in-bounds 4-neighbours of coord."""
    row, col = coord
    for d_row, d_col in MOVES:
        n_row, n_col = row + d_row, col + d_col
        if 0 <= n_row < shape[0] and 0 <= n_col < shape[1]:
            yield (n_row, n_col)


def reconstruct_path(parents: Dict[Coord, Coord], start: Coord, end: Coord) -> List[List[int]]:
    """Rebuild a path from start to end using parent pointers."""
    path = [end]
    current = end
    while current != start:
        current = parents[current]
        path.append(current)
    path.reverse()
    return [[row, col] for row, col in path]


def prepare_search(maze_matrix, start_point, end_point):
    """Validate search inputs and return (maze ndarray, start tuple, end tuple)."""
    try:
        maze = np.asarray(maze_matrix)
    except (ValueError, TypeError) as exc:
        raise ValueError(f"maze_matrix cannot be converted to an array: {exc}") from exc
    if maze.ndim != 2 or maze.size == 0:
        raise ValueError("maze_matrix must be a non-empty 2D array")
    if maze.dtype.kind not in "biuf":
        raise ValueError(f"maze_matrix must contain numeric values only, got dtype {maze.dtype}")
    start = to_coordinate(start_point, "start_point")
    end = to_coordinate(end_point, "end_point")
    for name, point in (("start_point", start), ("end_point", end)):
        if not in_bounds(maze.shape, point):
            raise ValueError(
                f"{name} {list(point)} is out of bounds for maze of shape {maze.shape}"
            )
        if maze[point] != OPEN:
            raise ValueError(f"{name} {list(point)} lies on a wall cell")
    return maze, start, end


def snap_to_passage(value: int, odd: int) -> int:
    """Snap a grid index onto an odd (cell) index inside an odd-sized grid."""
    if value >= odd:
        value = odd - 1
    if value % 2 == 1:
        return value
    return value + 1 if value + 1 <= odd - 2 else value - 1


def prepare_generation(size, start_point=(0, 0)) -> GridLayout:
    """Validate generation parameters and compute the maze layout.

    Mazes are built on an odd-sized grid of cells. For an even requested size,
    the generated grid is one smaller and padded with a wall row/column so the
    returned matrix always has shape (size, size).
    """
    if isinstance(size, bool) or not isinstance(size, (int, np.integer)):
        raise ValueError(f"size must be an integer, got {size!r}")
    size = int(size)
    if size < 3:
        raise ValueError(f"size must be at least 3, got {size}")
    raw_start = to_coordinate(start_point, "start_point")
    if not in_bounds((size, size), raw_start):
        raise ValueError(
            f"start_point {list(raw_start)} is out of bounds for maze of size {size}"
        )
    odd = size if size % 2 == 1 else size - 1
    start_grid = (
        snap_to_passage(raw_start[0], odd),
        snap_to_passage(raw_start[1], odd),
    )
    cells = (odd - 1) // 2
    start_cell = ((start_grid[0] - 1) // 2, (start_grid[1] - 1) // 2)
    end_grid = (odd - 2, odd - 2)
    return GridLayout(
        size=size,
        cells=cells,
        start_grid=start_grid,
        start_cell=start_cell,
        end_grid=end_grid,
    )
