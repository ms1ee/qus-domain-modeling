"""Shared helpers used by generators, solvers and analysis tools."""

from collections import deque

import numpy as np

from config import PATH, WALL

NEIGHBOR_OFFSETS = ((-1, 0), (1, 0), (0, -1), (0, 1))
CELL_OFFSETS = ((-2, 0), (2, 0), (0, -2), (0, 2))

__all__ = [
    "PATH",
    "WALL",
    "NEIGHBOR_OFFSETS",
    "CELL_OFFSETS",
    "to_point",
    "to_list_point",
    "open_neighbors",
    "reconstruct_path",
    "flood_fill",
    "count_components",
    "build_result",
]


def to_point(value):
    """Convert a [row, col] sequence into a tuple of Python ints.

    Raises TypeError when the value is not a length-2 sequence of integers.
    """
    if isinstance(value, np.ndarray):
        value = value.tolist()
    if not isinstance(value, (list, tuple)) or len(value) != 2:
        raise TypeError("coordinate must be a sequence of two integers [row, col]")
    coords = []
    for item in value:
        if isinstance(item, bool) or not isinstance(item, (int, np.integer)):
            raise TypeError(
                f"coordinate values must be integers, got {type(item).__name__}"
            )
        coords.append(int(item))
    return (coords[0], coords[1])


def to_list_point(point):
    """Convert a (row, col) tuple into a [row, col] list of Python ints."""
    return [int(point[0]), int(point[1])]


def open_neighbors(maze, point):
    """Return the open (PATH) 4-connected neighbours of a point."""
    rows, cols = maze.shape
    r, c = point
    result = []
    for dr, dc in NEIGHBOR_OFFSETS:
        nr, nc = r + dr, c + dc
        if 0 <= nr < rows and 0 <= nc < cols and maze[nr, nc] == PATH:
            result.append((nr, nc))
    return result


def reconstruct_path(parent, start, end):
    """Rebuild the path from start to end by walking parent links backwards."""
    path = [end]
    node = end
    while node != start:
        node = parent[node]
        path.append(node)
    path.reverse()
    return path


def flood_fill(maze, start):
    """Return the set of open cells reachable from start."""
    visited = {start}
    queue = deque([start])
    while queue:
        current = queue.popleft()
        for neighbor in open_neighbors(maze, current):
            if neighbor not in visited:
                visited.add(neighbor)
                queue.append(neighbor)
    return visited


def count_components(maze):
    """Count the number of separate connected regions of open cells."""
    remaining = {(int(r), int(c)) for r, c in np.argwhere(maze == PATH)}
    count = 0
    while remaining:
        start = next(iter(remaining))
        region = flood_fill(maze, start)
        remaining -= region
        count += 1
    return count


def build_result(found, path, explored, elapsed):
    """Build the standard solver result dictionary."""
    return {
        "found_solution": bool(found),
        "path": path,
        "explored_nodes_count": int(explored),
        "path_length": len(path),
        "search_time": float(elapsed),
    }
