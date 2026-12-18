"""Shared grid helpers used by generators, solvers, validator and analysis.

Conventions:
    * Maze matrices are 2-D arrays where 0 = open path and 1 = wall.
    * Coordinates are [row, column] pairs; internally tuples of Python ints.
"""
from __future__ import annotations

import numbers
from collections import deque
from typing import Any, Dict, List, Optional, Tuple

import numpy as np

OPEN = 0
WALL = 1
# Up, down, left, right
DIRECTIONS: Tuple[Tuple[int, int], ...] = ((-1, 0), (1, 0), (0, -1), (0, 1))
Coord = Tuple[int, int]


def to_coordinate(point: Any) -> Coord:
    """Convert a [row, column] value into a tuple of ints.

    Raises:
        ValueError: if the point is not a pair.
        TypeError: if a component is not an integer.
    """
    if isinstance(point, np.ndarray):
        point = point.tolist()
    if not isinstance(point, (list, tuple)) or len(point) != 2:
        raise ValueError(f"coordinate must be a [row, column] pair, got {point!r}")
    values: List[int] = []
    for value in point:
        if isinstance(value, bool) or not isinstance(value, numbers.Integral):
            raise TypeError(f"coordinate components must be integers, got {value!r}")
        values.append(int(value))
    return values[0], values[1]


def check_point_in_maze(maze: np.ndarray, point: Any, name: str = "point") -> Coord:
    """Convert a point and verify it lies inside the maze bounds."""
    row, col = to_coordinate(point)
    rows, cols = maze.shape
    if not (0 <= row < rows and 0 <= col < cols):
        raise ValueError(
            f"{name} [{row}, {col}] is out of bounds for maze of shape {rows}x{cols}"
        )
    return row, col


def as_binary_maze(maze_matrix: Any) -> np.ndarray:
    """Validate a maze matrix and return it as a uint8 array of 0/1 values.

    Raises:
        ValueError: for empty, non-2D, non-convertible or non-binary matrices.
        TypeError: for non-numeric matrices.
    """
    try:
        arr = np.asarray(maze_matrix)
    except Exception as exc:  # numpy raises several exception types
        raise ValueError(f"maze matrix cannot be converted to an array: {exc}") from exc
    if arr.size == 0:
        raise ValueError("maze matrix is empty")
    if arr.ndim != 2:
        raise ValueError(f"maze matrix must be 2-dimensional, got {arr.ndim} dimension(s)")
    if arr.dtype.kind not in "biuf":
        raise TypeError(f"maze matrix must be numeric, got dtype {arr.dtype}")
    if not np.all((arr == 0) | (arr == 1)):
        raise ValueError("maze matrix may only contain 0 (path) and 1 (wall) values")
    return arr.astype(np.uint8)


def prepare_search_inputs(maze_matrix: Any, start_point: Any, end_point: Any):
    """Validate maze and endpoints for a search. Returns (maze, start, end)."""
    maze = as_binary_maze(maze_matrix)
    start = check_point_in_maze(maze, start_point, "start_point")
    end = check_point_in_maze(maze, end_point, "end_point")
    if maze[start] != OPEN:
        raise ValueError(f"start_point {list(start)} lies on a wall")
    if maze[end] != OPEN:
        raise ValueError(f"end_point {list(end)} lies on a wall")
    return maze, start, end


def normalize_generation_args(size: Any, start_point: Any) -> Tuple[int, Coord]:
    """Validate generator arguments. start_point is a cell index (default [0, 0])."""
    if isinstance(size, bool) or not isinstance(size, numbers.Integral):
        raise TypeError(f"size must be an integer, got {size!r}")
    size = int(size)
    if size < 1:
        raise ValueError(f"size must be a positive integer, got {size}")
    if start_point is None:
        start_point = [0, 0]
    row, col = to_coordinate(start_point)
    if not (0 <= row < size and 0 <= col < size):
        raise ValueError(
            f"start_point [{row}, {col}] is out of bounds for maze with {size}x{size} cells"
        )
    return size, (row, col)


def cell_to_matrix(row: int, col: int) -> Coord:
    """Map a cell index to its matrix coordinate."""
    return 2 * row + 1, 2 * col + 1


def open_neighbors(maze: np.ndarray, node: Coord) -> List[Coord]:
    """Return 4-connected open neighbours of a node in a fixed order."""
    row, col = node
    rows, cols = maze.shape
    result: List[Coord] = []
    for d_row, d_col in DIRECTIONS:
        n_row, n_col = row + d_row, col + d_col
        if 0 <= n_row < rows and 0 <= n_col < cols and maze[n_row, n_col] == OPEN:
            result.append((n_row, n_col))
    return result


def bfs_distances(maze: np.ndarray, start: Coord) -> Dict[Coord, int]:
    """Breadth-first distances from start to every reachable open cell."""
    dist: Dict[Coord, int] = {start: 0}
    queue = deque([start])
    while queue:
        node = queue.popleft()
        for nb in open_neighbors(maze, node):
            if nb not in dist:
                dist[nb] = dist[node] + 1
                queue.append(nb)
    return dist


def farthest_cell(maze: np.ndarray, start: Coord) -> Coord:
    """Return the reachable open cell with the greatest BFS distance from start."""
    dist = bfs_distances(maze, start)
    return max(dist.items(), key=lambda item: (item[1], item[0]))[0]


def count_open_components(maze: np.ndarray) -> int:
    """Count connected regions formed by open cells."""
    visited = np.zeros(maze.shape, dtype=bool)
    count = 0
    for row, col in zip(*np.nonzero(maze == OPEN)):
        coord = (int(row), int(col))
        if visited[coord]:
            continue
        count += 1
        for node in bfs_distances(maze, coord):
            visited[node] = True
    return count


def reconstruct_path(parents: Dict[Coord, Optional[Coord]], end: Coord) -> List[List[int]]:
    """Rebuild a start-to-end coordinate list from a parent map."""
    path: List[List[int]] = []
    node: Optional[Coord] = end
    while node is not None:
        path.append([node[0], node[1]])
        node = parents.get(node)
    path.reverse()
    return path


def build_search_result(
    found: bool,
    path: List[List[int]],
    explored: int,
    search_time: float,
    error: Optional[str] = None,
) -> Dict[str, Any]:
    """Build the standard result dictionary returned by all solvers.

    path_length is the number of coordinates in the path (len(path)); it is 0
    when no path was found.
    """
    return {
        "found_solution": bool(found),
        "path": [[int(p[0]), int(p[1])] for p in path],
        "explored_nodes_count": int(explored),
        "path_length": len(path),
        "search_time": float(search_time),
        "error": error,
    }
