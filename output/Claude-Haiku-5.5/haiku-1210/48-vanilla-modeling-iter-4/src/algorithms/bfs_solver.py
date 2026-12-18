"""Breadth-first search pathfinding (guaranteed shortest path)."""
from __future__ import annotations

import time
from collections import deque
from typing import Deque, Dict, Tuple

import numpy as np

from algorithms.common import (
    PathResult,
    check_maze_matrix,
    check_point_on_path,
    open_neighbors,
    reconstruct_path,
)


def solve(maze_matrix, start_point, end_point) -> PathResult:
    """Find the shortest path with a FIFO queue.

    Returns:
        PathResult with the shortest path as [row, col] coordinates.

    Raises:
        TypeError, ValueError: On invalid maze or endpoints.
    """
    maze = check_maze_matrix(maze_matrix)
    start = tuple(check_point_on_path(maze, start_point, "start_point"))
    end = tuple(check_point_on_path(maze, end_point, "end_point"))

    began = time.perf_counter()
    visited = np.zeros(maze.shape, dtype=np.uint8)
    parent: Dict[Tuple[int, int], Tuple[int, int]] = {}
    queue: Deque[Tuple[int, int]] = deque([start])
    visited[start] = 1
    explored = 0
    found = False

    while queue:
        node = queue.popleft()
        explored += 1
        if node == end:
            found = True
            break
        for n_row, n_col in open_neighbors(maze, node[0], node[1]):
            if not visited[n_row, n_col]:
                visited[n_row, n_col] = 1
                parent[(n_row, n_col)] = node
                queue.append((n_row, n_col))

    elapsed = time.perf_counter() - began
    if not found:
        return PathResult([], explored, elapsed, 0, False, visited)
    path = reconstruct_path(parent, start, end)
    return PathResult(path, explored, elapsed, len(path), True, visited)
