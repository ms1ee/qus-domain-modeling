"""Shared grid utilities for maze generation, solving, validation and analysis."""

from collections import deque
from typing import Any, Dict, Iterator, List, Optional, Tuple

import numpy as np

from config import DIRECTIONS, MAX_MAZE_SIZE, MIN_MAZE_SIZE, PATH, WALL

Coord = Tuple[int, int]


def normalize_point(point: Any, shape: Optional[Tuple[int, int]] = None,
                    name: str = "point") -> List[int]:
    """Convert a [row, column] coordinate into a list of Python ints.

    Raises ValueError with a descriptive message for invalid input.
    """
    if point is None:
        raise ValueError(f"{name} must not be None")
    if isinstance(point, np.ndarray):
        point = point.tolist()
    if not isinstance(point, (list, tuple)) or len(point) != 2:
        raise ValueError(f"{name} must be a coordinate pair [row, column], got {point!r}")
    coords: List[int] = []
    for value in point:
        if isinstance(value, bool) or not isinstance(value, (int, np.integer)):
            raise ValueError(f"{name} coordinates must be integers, got {value!r}")
        coords.append(int(value))
    if shape is not None:
        rows, cols = shape
        if not (0 <= coords[0] < rows and 0 <= coords[1] < cols):
            raise ValueError(f"{name} {coords} is out of bounds for maze shape {tuple(shape)}")
    return coords


def check_matrix(maze_matrix: Any) -> Optional[str]:
    """Return an error description for an unusable maze matrix, or None if usable."""
    if not isinstance(maze_matrix, np.ndarray):
        return f"maze_matrix must be a numpy.ndarray, got {type(maze_matrix).__name__}"
    if maze_matrix.size == 0:
        return "maze_matrix is empty"
    if maze_matrix.ndim != 2:
        return f"maze_matrix must be 2-dimensional, got {maze_matrix.ndim} dimension(s)"
    if maze_matrix.dtype.kind not in "biuf":
        return f"maze_matrix must have a numeric dtype, got {maze_matrix.dtype}"
    values = np.unique(maze_matrix)
    if not np.all(np.isin(values, [0, 1])):
        return "maze_matrix may only contain 0 (path) and 1 (wall) values"
    return None


def parse_size(size: Any) -> Tuple[int, int]:
    """Parse an int or (rows, cols) pair into validated dimensions."""
    if isinstance(size, (list, tuple, np.ndarray)):
        values = list(size)
        if len(values) != 2:
            raise ValueError("size must be an int or a (rows, cols) pair")
    elif isinstance(size, (int, np.integer)) and not isinstance(size, bool):
        values = [size, size]
    else:
        raise ValueError(f"size must be an int or a (rows, cols) pair, got {size!r}")
    parsed: List[int] = []
    for value in values:
        if isinstance(value, bool) or not isinstance(value, (int, np.integer)):
            raise ValueError(f"size values must be integers, got {value!r}")
        if value < MIN_MAZE_SIZE:
            raise ValueError(f"maze dimensions must be at least {MIN_MAZE_SIZE}, got {value}")
        if value > MAX_MAZE_SIZE:
            raise ValueError(f"maze dimensions must not exceed {MAX_MAZE_SIZE}, got {value}")
        parsed.append(int(value))
    return parsed[0], parsed[1]


def cell_bounds(rows: int, cols: int) -> Tuple[int, int]:
    """Largest odd cell index along each axis (cells live at odd indices)."""
    max_r = rows - 2 if (rows - 2) % 2 == 1 else rows - 3
    max_c = cols - 2 if (cols - 2) % 2 == 1 else cols - 3
    return max_r, max_c


def _snap(value: int, max_index: int) -> int:
    if value % 2 == 0:
        value = value - 1 if value - 1 >= 1 else value + 1
    if value > max_index:
        value -= 2
    return value


def snap_start_cell(start: List[int], rows: int, cols: int) -> Coord:
    """Map a start coordinate to the nearest maze cell (odd indices)."""
    max_r, max_c = cell_bounds(rows, cols)
    return _snap(start[0], max_r), _snap(start[1], max_c)


def open_neighbors(maze: np.ndarray, r: int, c: int) -> Iterator[Coord]:
    """Yield orthogonal neighbours of (r, c) that are open paths."""
    rows, cols = maze.shape
    for dr, dc in DIRECTIONS:
        nr, nc = r + dr, c + dc
        if 0 <= nr < rows and 0 <= nc < cols and maze[nr, nc] == PATH:
            yield (nr, nc)


def bfs_distances(maze: np.ndarray, source: Coord) -> Dict[Coord, int]:
    """Breadth-first distances (in steps) from source to every reachable open cell."""
    dist: Dict[Coord, int] = {source: 0}
    queue = deque([source])
    while queue:
        node = queue.popleft()
        for nb in open_neighbors(maze, node[0], node[1]):
            if nb not in dist:
                dist[nb] = dist[node] + 1
                queue.append(nb)
    return dist


def find_components(maze: np.ndarray) -> List[List[Coord]]:
    """Return the connected components of open cells."""
    rows, cols = maze.shape
    seen = set()
    components: List[List[Coord]] = []
    for r in range(rows):
        for c in range(cols):
            if maze[r, c] == PATH and (r, c) not in seen:
                reached = bfs_distances(maze, (r, c))
                seen.update(reached)
                components.append(list(reached))
    return components


def farthest_cell(maze: np.ndarray, source: List[int]) -> List[int]:
    """Return the open cell farthest (in steps) from source as [row, col]."""
    dist = bfs_distances(maze, (source[0], source[1]))
    far = max(dist.items(), key=lambda item: (item[1], item[0]))[0]
    return [int(far[0]), int(far[1])]


def connect_point(maze: np.ndarray, point: List[int]) -> None:
    """Carve the shortest wall corridor from point to the nearest open cell.

    Intermediate cells are all walls before carving, so the corridor attaches
    to the open region at a single point.
    """
    start = (point[0], point[1])
    if maze[start] == PATH:
        return
    rows, cols = maze.shape
    parent: Dict[Coord, Optional[Coord]] = {start: None}
    queue = deque([start])
    goal: Optional[Coord] = None
    last: Optional[Coord] = None
    while queue and goal is None:
        node = queue.popleft()
        for dr, dc in DIRECTIONS:
            nr, nc = node[0] + dr, node[1] + dc
            if not (0 <= nr < rows and 0 <= nc < cols) or (nr, nc) in parent:
                continue
            parent[(nr, nc)] = node
            if maze[nr, nc] == PATH:
                goal = (nr, nc)
                last = node
                break
            queue.append((nr, nc))
    if goal is None or last is None:
        raise ValueError("unable to connect start point to the maze")
    cursor: Optional[Coord] = last
    while cursor is not None:
        maze[cursor] = PATH
        cursor = parent[cursor]


def reconstruct_path(parent: Dict[Coord, Optional[Coord]], end: Coord) -> List[List[int]]:
    """Rebuild a start-to-end coordinate list from a parent map."""
    path: List[List[int]] = []
    node: Optional[Coord] = end
    while node is not None:
        path.append([int(node[0]), int(node[1])])
        node = parent[node]
    path.reverse()
    return path


def build_generation_result(maze: np.ndarray, start: List[int], end: List[int],
                            elapsed: float, extra: Dict[str, Any]) -> Dict[str, Any]:
    """Assemble the standard generator output dictionary."""
    rows, cols = maze.shape
    open_cells = int(np.count_nonzero(maze == PATH))
    statistics: Dict[str, Any] = {
        "rows": int(rows),
        "cols": int(cols),
        "open_cells": open_cells,
        "wall_cells": int(maze.size - open_cells),
    }
    statistics.update(extra)
    return {
        "maze_matrix": maze.astype(np.uint8),
        "start_point": [int(start[0]), int(start[1])],
        "end_point": [int(end[0]), int(end[1])],
        "generation_time": float(elapsed),
        "statistics": statistics,
    }


__all__ = [
    "Coord", "normalize_point", "check_matrix", "parse_size", "cell_bounds",
    "snap_start_cell", "open_neighbors", "bfs_distances", "find_components",
    "farthest_cell", "connect_point", "reconstruct_path", "build_generation_result",
    "WALL", "PATH",
]
