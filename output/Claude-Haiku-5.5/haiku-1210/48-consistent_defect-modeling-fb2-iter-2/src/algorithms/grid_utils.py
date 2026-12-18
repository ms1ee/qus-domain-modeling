"""Shared helpers for coordinate handling, matrix validation and grid search.

Conventions:
    * Maze matrices are 2-D numpy arrays of integers.
    * 0 denotes a path cell, 1 denotes a wall.
    * Coordinates are [row, column] pairs of Python ints.
"""
from __future__ import annotations

from collections import deque
from typing import Any, Dict, List, Optional, Tuple

import numpy as np

Coord = Tuple[int, int]

# Up, down, left, right
MOVES: Tuple[Coord, ...] = ((-1, 0), (1, 0), (0, -1), (0, 1))
PATH_VALUE = 0
WALL_VALUE = 1


def parse_coordinate(point: Any, name: str = "point") -> Coord:
    """Convert a [row, column] sequence into a tuple of ints."""
    if point is None:
        raise ValueError(f"{name} must not be None")
    if isinstance(point, np.ndarray):
        point = point.tolist()
    if not isinstance(point, (list, tuple)) or len(point) != 2:
        raise ValueError(f"{name} must be a [row, column] pair, got {point!r}")
    values: List[int] = []
    for value in point:
        if isinstance(value, bool) or not isinstance(value, (int, np.integer)):
            raise ValueError(f"{name} coordinates must be integers, got {point!r}")
        values.append(int(value))
    return (values[0], values[1])


def coord_to_list(coord: Coord) -> List[int]:
    """Convert a coordinate tuple into the canonical [row, column] list."""
    return [int(coord[0]), int(coord[1])]


def prepare_matrix(maze_matrix: Any) -> np.ndarray:
    """Validate that the input is a non-empty 2-D integer matrix with values 0/1."""
    if maze_matrix is None:
        raise ValueError("maze_matrix must not be None")
    if not isinstance(maze_matrix, np.ndarray):
        raise ValueError(
            f"maze_matrix must be a numpy.ndarray, got {type(maze_matrix).__name__}"
        )
    if maze_matrix.size == 0:
        raise ValueError("maze_matrix is empty")
    if maze_matrix.ndim != 2:
        raise ValueError(
            f"maze_matrix must be 2-dimensional, got {maze_matrix.ndim} dimensions"
        )
    if not np.issubdtype(maze_matrix.dtype, np.integer):
        raise ValueError(
            f"maze_matrix must have an integer data type, got {maze_matrix.dtype}"
        )
    if not np.isin(maze_matrix, (PATH_VALUE, WALL_VALUE)).all():
        raise ValueError("maze_matrix may only contain 0 (path) and 1 (wall) values")
    return maze_matrix


def in_bounds(matrix: np.ndarray, coord: Coord) -> bool:
    """Return True if the coordinate lies inside the matrix."""
    r, c = coord
    return 0 <= r < matrix.shape[0] and 0 <= c < matrix.shape[1]


def is_open(matrix: np.ndarray, coord: Coord) -> bool:
    """Return True if the coordinate is an in-bounds path cell."""
    return in_bounds(matrix, coord) and int(matrix[coord[0], coord[1]]) == PATH_VALUE


def validate_endpoints(matrix: np.ndarray, start_point: Any, end_point: Any) -> Tuple[Coord, Coord]:
    """Parse and check start and end coordinates against the matrix."""
    start = parse_coordinate(start_point, "start_point")
    end = parse_coordinate(end_point, "end_point")
    for name, coord in (("start_point", start), ("end_point", end)):
        if not in_bounds(matrix, coord):
            raise ValueError(
                f"{name} {coord_to_list(coord)} is out of bounds for matrix shape {matrix.shape}"
            )
        if int(matrix[coord[0], coord[1]]) != PATH_VALUE:
            raise ValueError(f"{name} {coord_to_list(coord)} is a wall, not a path cell")
    return start, end


def passable_neighbors(matrix: np.ndarray, coord: Coord) -> List[Coord]:
    """Return in-bounds path neighbours in the order up, down, left, right."""
    r, c = coord
    result: List[Coord] = []
    for dr, dc in MOVES:
        nxt = (r + dr, c + dc)
        if is_open(matrix, nxt):
            result.append(nxt)
    return result


def bfs_distances(matrix: np.ndarray, start: Coord) -> Dict[Coord, int]:
    """Return step distances from start to every reachable path cell."""
    distances: Dict[Coord, int] = {start: 0}
    queue = deque([start])
    while queue:
        node = queue.popleft()
        for nxt in passable_neighbors(matrix, node):
            if nxt not in distances:
                distances[nxt] = distances[node] + 1
                queue.append(nxt)
    return distances


def farthest_point(matrix: np.ndarray, start: Coord) -> Coord:
    """Return the reachable cell with the greatest distance from start."""
    best = start
    best_distance = -1
    for node, distance in bfs_distances(matrix, start).items():
        if distance >= best_distance:
            best, best_distance = node, distance
    return best


def reconstruct_path(parent: Dict[Coord, Optional[Coord]], end: Coord) -> List[Coord]:
    """Walk parent links back from end and return the path from start to end."""
    path: List[Coord] = []
    node: Optional[Coord] = end
    while node is not None:
        path.append(node)
        node = parent[node]
    path.reverse()
    return path


def build_search_result(
    found: bool,
    path: List[Coord],
    explored: int,
    elapsed: float,
    visited_order: List[Coord],
) -> Dict[str, Any]:
    """Build the standard solver result dictionary."""
    return {
        "found_solution": bool(found),
        "path": [coord_to_list(p) for p in path],
        "explored_nodes_count": int(explored),
        "path_length": len(path),
        "search_time": float(elapsed),
        "visited_order": [coord_to_list(p) for p in visited_order],
        "error": None,
    }
