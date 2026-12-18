"""Shared grid helpers for maze generation, solving and analysis.

Coordinate convention: every point is [row, column].
Maze encoding: 0 = open path, 1 = wall.
"""

import time
from collections import deque
from typing import Any, Dict, List, Tuple

import numpy as np

WALL = 1
PATH = 0
DIRECTIONS: Tuple[Tuple[int, int], ...] = ((-1, 0), (1, 0), (0, -1), (0, 1))

Point = Tuple[int, int]


def to_point(value: Any, name: str = "point") -> Point:
    """Convert a [row, column] value into a tuple of Python ints.

    Raises TypeError for wrong container/element types and ValueError for a
    wrong number of coordinates.
    """
    if isinstance(value, np.ndarray):
        value = value.tolist()
    if not isinstance(value, (list, tuple)):
        raise TypeError(
            f"{name} must be a list or tuple [row, column], got {type(value).__name__}"
        )
    if len(value) != 2:
        raise ValueError(
            f"{name} must contain exactly two values [row, column], got {len(value)}"
        )
    coords = []
    for item in value:
        if isinstance(item, bool) or not isinstance(item, (int, np.integer)):
            raise TypeError(
                f"{name} coordinates must be integers, got {type(item).__name__}"
            )
        coords.append(int(item))
    return coords[0], coords[1]


def to_maze_array(maze_matrix: Any) -> np.ndarray:
    """Convert input into a 2D numpy array, raising ValueError on failure."""
    if maze_matrix is None:
        raise ValueError("maze matrix is None")
    try:
        maze = np.asarray(maze_matrix)
    except (ValueError, TypeError) as exc:
        raise ValueError(f"maze matrix could not be converted to an array: {exc}") from exc
    if maze.size == 0:
        raise ValueError("maze matrix is empty")
    if maze.ndim != 2:
        raise ValueError(f"maze matrix must be 2-dimensional, got {maze.ndim} dimensions")
    return maze


def prepare_search(maze_matrix: Any, start_point: Any, end_point: Any):
    """Validate search inputs and return (maze_array, start_tuple, end_tuple)."""
    maze = to_maze_array(maze_matrix)
    start = to_point(start_point, "start_point")
    end = to_point(end_point, "end_point")
    rows, cols = maze.shape
    for name, point in (("start_point", start), ("end_point", end)):
        if not (0 <= point[0] < rows and 0 <= point[1] < cols):
            raise ValueError(
                f"{name} {list(point)} is out of bounds for maze shape {maze.shape}"
            )
        if maze[point[0], point[1]] == WALL:
            raise ValueError(f"{name} {list(point)} is a wall")
    return maze, start, end


def open_neighbors(maze: np.ndarray, point: Point) -> List[Point]:
    """Return the open (path) 4-neighbours of a point."""
    r, c = point
    rows, cols = maze.shape
    result: List[Point] = []
    for dr, dc in DIRECTIONS:
        nr, nc = r + dr, c + dc
        if 0 <= nr < rows and 0 <= nc < cols and maze[nr, nc] == PATH:
            result.append((nr, nc))
    return result


def reconstruct_path(parents: Dict[Point, Any], end: Point) -> List[List[int]]:
    """Rebuild a [row, column] path from a parent map ending at `end`."""
    path: List[List[int]] = []
    node = end
    while node is not None:
        path.append([node[0], node[1]])
        node = parents[node]
    path.reverse()
    return path


def build_search_result(found: bool, path: List[List[int]], explored: int,
                        search_time: float) -> Dict[str, Any]:
    """Create the standard result dictionary returned by every solver."""
    return {
        "found_solution": bool(found),
        "path": path,
        "explored_nodes_count": int(explored),
        "search_time": float(search_time),
        "path_length": max(len(path) - 1, 0),
    }


def bfs_distances(maze: np.ndarray, start: Point) -> Dict[Point, int]:
    """Breadth-first distances from `start` to every reachable open cell."""
    dist: Dict[Point, int] = {start: 0}
    queue = deque([start])
    while queue:
        node = queue.popleft()
        for nb in open_neighbors(maze, node):
            if nb not in dist:
                dist[nb] = dist[node] + 1
                queue.append(nb)
    return dist


def count_components(maze: np.ndarray) -> int:
    """Count the number of connected regions formed by open cells."""
    visited = np.zeros(maze.shape, dtype=bool)
    components = 0
    for r, c in np.argwhere(maze == PATH):
        if visited[r, c]:
            continue
        components += 1
        visited[r, c] = True
        queue = deque([(int(r), int(c))])
        while queue:
            node = queue.popleft()
            for nb in open_neighbors(maze, node):
                if not visited[nb[0], nb[1]]:
                    visited[nb[0], nb[1]] = True
                    queue.append(nb)
    return components


def count_open_cells(maze: np.ndarray) -> int:
    """Return the number of open (path) cells."""
    return int(np.count_nonzero(maze == PATH))


def now() -> float:
    """High resolution timer used by solvers and generators."""
    return time.perf_counter()
