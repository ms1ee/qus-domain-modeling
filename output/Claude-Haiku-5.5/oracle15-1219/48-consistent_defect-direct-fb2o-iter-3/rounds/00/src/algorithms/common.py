"""Shared helpers for generators, solvers, the validator and the analyzer."""

from collections import deque
from typing import Dict, Iterable, Iterator, List, Tuple

import numpy as np

from config import MIN_MAZE_DIMENSION, PATH_VALUE, WALL_VALUE

Point = Tuple[int, int]
DIRECTIONS: Tuple[Point, ...] = ((-1, 0), (1, 0), (0, -1), (0, 1))


def normalize_size(size) -> Tuple[int, int]:
    """Convert an int or (rows, cols) pair into a validated (rows, cols) tuple."""
    if isinstance(size, (bool, np.bool_)):
        raise TypeError("size must be an integer or a (rows, cols) pair")
    if isinstance(size, (int, np.integer)):
        rows = cols = int(size)
    else:
        try:
            seq = list(size)
        except TypeError:
            raise TypeError("size must be an integer or a (rows, cols) pair")
        if len(seq) != 2:
            raise ValueError("size must contain exactly two dimensions (rows, cols)")
        for value in seq:
            if isinstance(value, (bool, np.bool_)) or not isinstance(value, (int, np.integer)):
                raise TypeError(f"size dimensions must be integers, got {value!r}")
        rows, cols = int(seq[0]), int(seq[1])
    if rows < 0 or cols < 0:
        raise ValueError(f"maze size must not be negative, got {rows}x{cols}")
    if rows < MIN_MAZE_DIMENSION or cols < MIN_MAZE_DIMENSION:
        raise ValueError(
            f"maze dimensions must be at least {MIN_MAZE_DIMENSION}, got {rows}x{cols}"
        )
    return rows, cols


def to_point(point, name: str = "point") -> Point:
    """Convert a [row, col] sequence into a tuple of Python ints."""
    if point is None:
        raise ValueError(f"{name} must not be None")
    try:
        seq = list(point)
    except TypeError:
        raise TypeError(f"{name} must be a sequence [row, col]")
    if len(seq) != 2:
        raise ValueError(f"{name} must contain exactly two coordinates [row, col]")
    coords: List[int] = []
    for value in seq:
        if isinstance(value, (bool, np.bool_)) or not isinstance(value, (int, np.integer)):
            raise TypeError(f"{name} coordinates must be integers, got {value!r}")
        coords.append(int(value))
    return coords[0], coords[1]


def check_maze_matrix(maze_matrix) -> np.ndarray:
    """Validate that the input is a non-empty 2-D integer matrix of 0/1 values."""
    if not isinstance(maze_matrix, np.ndarray):
        raise TypeError("maze_matrix must be a numpy.ndarray")
    if maze_matrix.size == 0:
        raise ValueError("maze_matrix is empty")
    if maze_matrix.ndim != 2:
        raise ValueError(
            f"maze_matrix must be 2-dimensional, got {maze_matrix.ndim} dimensions"
        )
    if maze_matrix.dtype.kind not in ("i", "u"):
        raise TypeError(f"maze_matrix must have an integer dtype, got {maze_matrix.dtype}")
    if not np.isin(maze_matrix, (PATH_VALUE, WALL_VALUE)).all():
        raise ValueError("maze_matrix may only contain 0 (path) and 1 (wall)")
    return maze_matrix


def check_point_on_path(maze: np.ndarray, point: Point, name: str) -> None:
    """Raise ValueError if the point is out of bounds or on a wall."""
    rows, cols = maze.shape
    r, c = point
    if not (0 <= r < rows and 0 <= c < cols):
        raise ValueError(f"{name} {list(point)} is out of bounds for maze shape {maze.shape}")
    if int(maze[r, c]) != PATH_VALUE:
        raise ValueError(f"{name} {list(point)} is a wall, not a path cell")


def prepare_search(maze_matrix, start_point, end_point):
    """Validate maze and endpoints, returning (maze, start_tuple, end_tuple)."""
    maze = check_maze_matrix(maze_matrix)
    start = to_point(start_point, "start_point")
    end = to_point(end_point, "end_point")
    check_point_on_path(maze, start, "start_point")
    check_point_on_path(maze, end, "end_point")
    return maze, start, end


def iter_neighbors(point: Point, shape: Tuple[int, int]) -> Iterator[Point]:
    """Yield in-bounds 4-connected neighbours in a fixed order (up, down, left, right)."""
    r, c = int(point[0]), int(point[1])
    rows, cols = shape
    for dr, dc in DIRECTIONS:
        nr, nc = r + dr, c + dc
        if 0 <= nr < rows and 0 <= nc < cols:
            yield (nr, nc)


def bfs_distances(maze: np.ndarray, start: Point) -> Dict[Point, int]:
    """Return BFS step distances from start to every reachable path cell."""
    dist: Dict[Point, int] = {start: 0}
    queue = deque([start])
    while queue:
        node = queue.popleft()
        for nb in iter_neighbors(node, maze.shape):
            if nb not in dist and int(maze[nb]) == PATH_VALUE:
                dist[nb] = dist[node] + 1
                queue.append(nb)
    return dist


def reconstruct_path(parent: Dict[Point, object], end: Point) -> List[Point]:
    """Rebuild a start-to-end path from a parent map."""
    path: List[Point] = []
    node = end
    while node is not None:
        path.append(node)
        node = parent[node]
    path.reverse()
    return path


def to_coordinate_list(points: Iterable[Point]) -> List[List[int]]:
    """Convert coordinate tuples into plain [row, col] lists of ints."""
    return [[int(r), int(c)] for r, c in points]
