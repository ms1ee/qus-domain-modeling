"""Shared helpers for coordinate handling, grid traversal, and search results.

Coordinates are always [row, column]. Internally points are represented as
tuples of Python ints; outputs for paths are lists of [row, column] lists.
"""

from collections import deque
from typing import Any, Dict, Iterator, List, Optional, Tuple

import numpy as np

Point = Tuple[int, int]
DIRECTIONS = ((-1, 0), (1, 0), (0, -1), (0, 1))


def to_point(value: Any, name: str = "point") -> Point:
    """Convert a [row, column] sequence into a tuple of two Python ints.

    Raises:
        ValueError: if the value is None or does not have exactly two components.
        TypeError: if the value is not a sequence or its components are not integers.
    """
    if value is None:
        raise ValueError(f"{name} must not be None")
    if isinstance(value, (str, bytes, dict)):
        raise TypeError(f"{name} must be a [row, column] sequence, got {type(value).__name__}")
    try:
        items = list(value)
    except TypeError as exc:
        raise TypeError(f"{name} must be a [row, column] sequence") from exc
    if len(items) != 2:
        raise ValueError(f"{name} must have exactly 2 components [row, column], got {len(items)}")
    coords = []
    for item in items:
        if isinstance(item, bool) or not isinstance(item, (int, np.integer)):
            raise TypeError(f"{name} coordinates must be integers, got {type(item).__name__}")
        coords.append(int(item))
    return (coords[0], coords[1])


def open_mask(maze: Any) -> List[List[bool]]:
    """Return a nested Python list of booleans where True marks an open (0) cell."""
    return (np.asarray(maze) == 0).tolist()


def iter_open_neighbors(point: Point, open_grid: List[List[bool]]) -> Iterator[Point]:
    """Yield the in-bounds, open 4-neighbours of ``point``."""
    rows = len(open_grid)
    cols = len(open_grid[0]) if rows else 0
    r, c = point
    for dr, dc in DIRECTIONS:
        nr, nc = r + dr, c + dc
        if 0 <= nr < rows and 0 <= nc < cols and open_grid[nr][nc]:
            yield (nr, nc)


def count_open_neighbors(point: Point, open_grid: List[List[bool]]) -> int:
    """Count open 4-neighbours of ``point``."""
    return sum(1 for _ in iter_open_neighbors(point, open_grid))


def bfs_distances(open_grid: List[List[bool]], start: Point) -> Dict[Point, int]:
    """Return shortest step distances from ``start`` to every reachable open cell."""
    distances: Dict[Point, int] = {start: 0}
    queue = deque([start])
    while queue:
        node = queue.popleft()
        for nb in iter_open_neighbors(node, open_grid):
            if nb not in distances:
                distances[nb] = distances[node] + 1
                queue.append(nb)
    return distances


def farthest_cell(open_grid: List[List[bool]], start: Point) -> Tuple[Point, int]:
    """Return the reachable cell farthest from ``start`` and its distance."""
    distances = bfs_distances(open_grid, start)
    best_point, best_distance = max(distances.items(), key=lambda kv: (kv[1], kv[0]))
    return best_point, best_distance


def count_components(open_grid: List[List[bool]]) -> int:
    """Count connected regions formed by open cells."""
    seen = set()
    count = 0
    for r, row in enumerate(open_grid):
        for c, is_open in enumerate(row):
            if is_open and (r, c) not in seen:
                count += 1
                seen.update(bfs_distances(open_grid, (r, c)).keys())
    return count


def reconstruct_path(parent: Dict[Point, Optional[Point]], end: Point) -> List[List[int]]:
    """Rebuild a [row, column] path list from a parent map ending at ``end``."""
    path: List[Point] = []
    node: Optional[Point] = end
    while node is not None:
        path.append(node)
        node = parent[node]
    path.reverse()
    return [[r, c] for r, c in path]


def manhattan(a: Point, b: Point) -> int:
    """Manhattan distance between two points."""
    return abs(a[0] - b[0]) + abs(a[1] - b[1])


def make_result(found: bool, path: List[List[int]], explored: int, elapsed: float) -> Dict[str, Any]:
    """Build the standard solver result dictionary.

    ``path_length`` is the number of steps (edges) in the path; 0 when not found.
    """
    path_length = max(len(path) - 1, 0) if found else 0
    return {
        "found_solution": bool(found),
        "path": path,
        "explored_nodes_count": int(explored),
        "path_length": int(path_length),
        "search_time": float(elapsed),
    }
