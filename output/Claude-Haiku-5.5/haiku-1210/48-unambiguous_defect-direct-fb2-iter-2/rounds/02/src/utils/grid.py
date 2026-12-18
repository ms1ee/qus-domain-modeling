"""Shared grid helpers used by generators, solvers, validators and analyzers.

Conventions:
    * Maze matrices are 2-D numpy arrays where 0 is an open path and 1 is a wall.
    * Points are (row, column) tuples of Python ints.
    * Connectivity is 4-neighbourhood (up, down, left, right).
"""

from collections import deque
from typing import Dict, List, Optional, Sequence, Tuple

import numpy as np

Point = Tuple[int, int]

DIRECTIONS4 = ((-1, 0), (1, 0), (0, -1), (0, 1))


def parse_point(point) -> Point:
    """Convert a [row, column] sequence into a tuple of Python ints.

    Raises:
        ValueError: If the point is missing, not a sequence of two integers,
            or contains booleans / non-integral values.
    """
    if point is None:
        raise ValueError("point must not be None")
    if isinstance(point, (str, bytes, dict)):
        raise ValueError("point must be a sequence [row, column]")
    try:
        seq = list(point)
    except TypeError as exc:
        raise ValueError("point must be a sequence [row, column]") from exc
    if len(seq) != 2:
        raise ValueError(f"point must have exactly 2 components [row, column], got {len(seq)}")
    coords: List[int] = []
    for value in seq:
        if isinstance(value, (bool, np.bool_)):
            raise ValueError(f"point coordinates must be integers, got boolean {value!r}")
        if isinstance(value, (int, np.integer)):
            coords.append(int(value))
        elif isinstance(value, (float, np.floating)) and float(value).is_integer():
            coords.append(int(value))
        else:
            raise ValueError(f"point coordinates must be integers, got {value!r}")
    return (coords[0], coords[1])


def point_in_bounds(point: Point, shape: Tuple[int, int]) -> bool:
    """Return True if the point lies inside a matrix of the given shape."""
    r, c = point
    return 0 <= r < shape[0] and 0 <= c < shape[1]


def open_neighbors(maze: np.ndarray, point: Point) -> List[Point]:
    """Return the open (0-valued) 4-neighbours of a point."""
    r, c = point
    rows, cols = maze.shape
    result: List[Point] = []
    for dr, dc in DIRECTIONS4:
        nr, nc = r + dr, c + dc
        if 0 <= nr < rows and 0 <= nc < cols and maze[nr, nc] == 0:
            result.append((nr, nc))
    return result


def bfs_distances(maze: np.ndarray, start: Point) -> np.ndarray:
    """Return a matrix of BFS step distances from start (-1 if unreachable)."""
    dist = np.full(maze.shape, -1, dtype=np.int64)
    dist[start] = 0
    queue = deque([start])
    while queue:
        node = queue.popleft()
        for nb in open_neighbors(maze, node):
            if dist[nb] < 0:
                dist[nb] = dist[node] + 1
                queue.append(nb)
    return dist


def farthest_open_cell(maze: np.ndarray, start: Point) -> Tuple[Point, int]:
    """Return the reachable open cell farthest from start and its distance."""
    dist = bfs_distances(maze, start)
    flat_index = int(np.argmax(dist))
    r, c = np.unravel_index(flat_index, dist.shape)
    return (int(r), int(c)), int(dist[r, c])


def label_components(maze: np.ndarray) -> Tuple[np.ndarray, int]:
    """Label connected regions of open cells.

    Returns:
        (labels, count) where labels is an int matrix (-1 for walls) and
        count is the number of connected open regions.
    """
    labels = np.full(maze.shape, -1, dtype=np.int64)
    count = 0
    for r, c in np.argwhere(maze == 0):
        start = (int(r), int(c))
        if labels[start] >= 0:
            continue
        labels[start] = count
        queue = deque([start])
        while queue:
            node = queue.popleft()
            for nb in open_neighbors(maze, node):
                if labels[nb] < 0:
                    labels[nb] = count
                    queue.append(nb)
        count += 1
    return labels, count


def is_connected(maze: np.ndarray) -> bool:
    """Return True if all open cells form exactly one connected region."""
    _, count = label_components(maze)
    return count == 1


def reconstruct_path(parent: Dict[Point, Point], start: Point, end: Point) -> List[Point]:
    """Rebuild the start-to-end path from a parent map."""
    path = [end]
    node = end
    while node != start:
        node = parent[node]
        path.append(node)
    path.reverse()
    return path


def build_result(found: bool, path: Sequence[Point], explored: int, elapsed: float) -> dict:
    """Assemble the standard solver result dictionary."""
    path_list = [[int(r), int(c)] for r, c in path]
    return {
        "found_solution": bool(found),
        "path": path_list,
        "explored_nodes_count": int(explored),
        "path_length": max(len(path_list) - 1, 0),
        "search_time": float(elapsed),
    }
