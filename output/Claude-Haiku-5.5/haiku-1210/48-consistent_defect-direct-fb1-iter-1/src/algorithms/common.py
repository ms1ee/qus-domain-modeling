"""Shared grid helpers used by generators, solvers, the validator and analyzers."""

import numbers
from collections import deque
from typing import Dict, Iterable, Iterator, List, Optional, Sequence, Tuple

import numpy as np

from config import ALGORITHM_ALIASES, DIRECTIONS, PATH_VALUE, WALL_VALUE

Coord = Tuple[int, int]


def to_coord(point, name: str = "point") -> Coord:
    """Convert a [row, column] sequence into an integer tuple, validating its format."""
    if point is None or isinstance(point, (str, bytes, dict)):
        raise TypeError(f"{name} must be a sequence of two integers [row, column], got {point!r}")
    try:
        items = list(point)
    except TypeError as exc:
        raise TypeError(f"{name} must be a sequence of two integers [row, column]") from exc
    if len(items) != 2:
        raise ValueError(f"{name} must contain exactly two values [row, column], got {len(items)}")
    for value in items:
        if isinstance(value, bool) or not isinstance(value, numbers.Integral):
            raise TypeError(f"{name} coordinates must be integers, got {value!r}")
    return int(items[0]), int(items[1])


def prepare_maze(maze_matrix) -> np.ndarray:
    """Validate a maze matrix and return a uint8 copy with values 0 (path) and 1 (wall)."""
    if maze_matrix is None:
        raise ValueError("maze matrix is None")
    if isinstance(maze_matrix, (str, bytes)):
        raise TypeError("maze matrix must be a numeric 2D array, got a string")
    try:
        arr = np.asarray(maze_matrix)
    except (ValueError, TypeError) as exc:
        raise TypeError(f"maze matrix cannot be converted to a numeric array: {exc}") from exc
    if arr.size == 0:
        raise ValueError("maze matrix is empty")
    if arr.ndim != 2:
        raise ValueError(f"maze matrix must be 2-dimensional, got {arr.ndim} dimension(s)")
    if arr.dtype.kind not in "biuf":
        raise TypeError(f"maze matrix must contain numeric values, got dtype {arr.dtype}")
    if np.any((arr != 0) & (arr != 1)):
        raise ValueError("maze matrix may only contain 0 (path) and 1 (wall) values")
    return arr.astype(np.uint8)


def check_point(maze: np.ndarray, point, name: str = "point") -> Coord:
    """Validate that a point is a [row, column] pair lying inside the maze."""
    row, col = to_coord(point, name)
    rows, cols = maze.shape
    if not (0 <= row < rows and 0 <= col < cols):
        raise ValueError(
            f"{name} [{row}, {col}] is out of bounds for maze of shape ({rows}, {cols})"
        )
    return row, col


def prepare_solver_input(maze_matrix, start_point, end_point):
    """Validate maze and endpoints for a solver; returns (uint8 maze, start, end)."""
    maze = prepare_maze(maze_matrix)
    start = check_point(maze, start_point, "start_point")
    end = check_point(maze, end_point, "end_point")
    if maze[start] != PATH_VALUE:
        raise ValueError(f"start_point {list(start)} is a wall cell")
    if maze[end] != PATH_VALUE:
        raise ValueError(f"end_point {list(end)} is a wall cell")
    return maze, start, end


def normalize_algorithm(name, allowed: Sequence[str]) -> str:
    """Normalize an algorithm name (case-insensitive, aliases allowed) and check it is supported."""
    if not isinstance(name, str):
        raise TypeError(f"algorithm name must be a string, got {type(name).__name__}")
    key = name.strip().lower()
    key = ALGORITHM_ALIASES.get(key, key)
    if key not in allowed:
        raise ValueError(f"unsupported algorithm '{name}'; choose one of: {', '.join(allowed)}")
    return key


def neighbors(shape: Tuple[int, int], cell: Coord) -> Iterator[Coord]:
    """Yield all in-bounds four-neighbours of a cell."""
    rows, cols = shape
    row, col = cell
    for d_row, d_col in DIRECTIONS:
        n_row, n_col = row + d_row, col + d_col
        if 0 <= n_row < rows and 0 <= n_col < cols:
            yield n_row, n_col


def open_neighbors(maze: np.ndarray, cell: Coord) -> Iterator[Coord]:
    """Yield in-bounds neighbours that are open path cells."""
    for nb in neighbors(maze.shape, cell):
        if maze[nb] == PATH_VALUE:
            yield nb


def bfs_distances(maze: np.ndarray, start: Coord) -> Dict[Coord, int]:
    """Breadth-first distances from start over open cells.

    The dictionary preserves BFS discovery order (insertion order).
    """
    dist: Dict[Coord, int] = {start: 0}
    queue = deque([start])
    while queue:
        cell = queue.popleft()
        for nb in open_neighbors(maze, cell):
            if nb not in dist:
                dist[nb] = dist[cell] + 1
                queue.append(nb)
    return dist


def count_components(maze: np.ndarray) -> int:
    """Count connected components of open path cells."""
    seen = set()
    count = 0
    rows, cols = maze.shape
    for row in range(rows):
        for col in range(cols):
            cell = (row, col)
            if maze[cell] == PATH_VALUE and cell not in seen:
                count += 1
                seen.update(bfs_distances(maze, cell).keys())
    return count


def reconstruct_path(parents: Dict[Coord, Optional[Coord]], start: Coord, end: Coord) -> List[Coord]:
    """Rebuild the start-to-end path by following parent links backwards from end."""
    path = []
    current = end
    while True:
        path.append(current)
        if current == start:
            break
        current = parents[current]
    path.reverse()
    return path


def to_list(cells: Iterable[Coord]) -> List[List[int]]:
    """Convert coordinate tuples into [row, column] lists."""
    return [[int(row), int(col)] for row, col in cells]


def manhattan(a: Coord, b: Coord) -> int:
    """Manhattan distance between two grid cells."""
    return abs(a[0] - b[0]) + abs(a[1] - b[1])


def make_result(found: bool, path: List[Coord], explored: int, elapsed: float,
                visit_order: Optional[List[Coord]] = None) -> dict:
    """Build the standard solver result dictionary."""
    path_cells = to_list(path)
    return {
        "found_solution": bool(found),
        "path": path_cells,
        "explored_nodes_count": int(explored),
        "path_length": len(path_cells),
        "search_time": float(elapsed),
        "visited_order": to_list(visit_order or []),
        "error": None,
    }
