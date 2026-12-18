"""Depth-first search pathfinding using an explicit stack."""

import time
from typing import Sequence

import numpy as np

from utils.grid import build_result, open_neighbors, reconstruct_path


def solve_dfs(maze_matrix: np.ndarray, start_point: Sequence[int], end_point: Sequence[int]) -> dict:
    """Find a path with depth-first search.

    Returns:
        dict with found_solution, path, explored_nodes_count, path_length, search_time.
    """
    maze = np.asarray(maze_matrix)
    start = (int(start_point[0]), int(start_point[1]))
    end = (int(end_point[0]), int(end_point[1]))

    t0 = time.perf_counter()
    visited = np.zeros(maze.shape, dtype=bool)
    parent = {}
    stack = [start]
    visited[start] = True
    explored = 0
    found = False

    while stack:
        node = stack.pop()
        explored += 1
        if node == end:
            found = True
            break
        for nb in open_neighbors(maze, node):
            if not visited[nb]:
                visited[nb] = True
                parent[nb] = node
                stack.append(nb)

    elapsed = time.perf_counter() - t0
    path = reconstruct_path(parent, start, end) if found else []
    return build_result(found, path, explored, elapsed)
