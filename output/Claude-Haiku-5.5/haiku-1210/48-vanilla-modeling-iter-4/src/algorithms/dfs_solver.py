"""Depth-first search pathfinding."""
from __future__ import annotations

import time
from typing import Dict, List, Tuple

import numpy as np

from algorithms.common import (
    PathResult,
    check_maze_matrix,
    check_point_on_path,
    open_neighbors,
    reconstruct_path,
)


def solve(maze_matrix, start_point, end_point) -> PathResult:
    """Find a path with stack-based DFS.

    Uses an explicit stack with parent pointers; backtracking happens when a
    branch is exhausted and the search pops an earlier node.

    Returns:
        PathResult whose path is a list of [row, col] coordinates (empty if
        no path exists).

    Raises:
        TypeError, ValueError: On invalid maze or endpoints.
    """
    maze = check_maze_matrix(maze_matrix)
    start = tuple(check_point_on_path(maze, start_point, "start_point"))
    end = tuple(check_point_on_path(maze, end_point, "end_point"))

    began = time.perf_counter()
    visited = np.zeros(maze.shape, dtype=np.uint8)
    parent: Dict[Tuple[int, int], Tuple[int, int]] = {}
    stack: List[Tuple[int, int]] = [start]
    explored = 0
    found = False

    while stack:
        node = stack.pop()
        if visited[node]:
            continue
        visited[node] = 1
        explored += 1
        if node == end:
            found = True
            break
        for n_row, n_col in open_neighbors(maze, node[0], node[1]):
            if not visited[n_row, n_col]:
                parent[(n_row, n_col)] = node
                stack.append((n_row, n_col))

    elapsed = time.perf_counter() - began
    if not found:
        return PathResult([], explored, elapsed, 0, False, visited)
    path = reconstruct_path(parent, start, end)
    return PathResult(path, explored, elapsed, len(path), True, visited)
