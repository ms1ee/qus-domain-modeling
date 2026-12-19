"""Shared helpers for maze solvers."""

import numpy as np

from config import MOVES, PATH


def open_neighbors(maze, row, col):
    """Return open orthogonal neighbours of (row, col) as (row, col) tuples."""
    rows, cols = maze.shape
    result = []
    for dr, dc in MOVES:
        nr, nc = row + dr, col + dc
        if 0 <= nr < rows and 0 <= nc < cols and maze[nr, nc] == PATH:
            result.append((nr, nc))
    return result


def reconstruct_path(parents, end):
    """Rebuild a list of [row, col] coordinates from a parent mapping."""
    path = []
    node = end
    while node is not None:
        path.append([int(node[0]), int(node[1])])
        node = parents[node]
    path.reverse()
    return path


def build_result(found, parents, end, explored, elapsed):
    """Assemble the standard solver result dictionary."""
    path = reconstruct_path(parents, end) if found else []
    return {
        "found": bool(found),
        "path": path,
        "explored_nodes_count": int(explored),
        "search_time": float(elapsed),
        "path_length": len(path),
    }


def as_point(point):
    """Convert a coordinate to a tuple of Python ints."""
    return int(point[0]), int(point[1])


def manhattan(a, b):
    """Manhattan distance between two (row, col) tuples."""
    return abs(a[0] - b[0]) + abs(a[1] - b[1])


__all__ = [
    "open_neighbors",
    "reconstruct_path",
    "build_result",
    "as_point",
    "manhattan",
    "np",
]
