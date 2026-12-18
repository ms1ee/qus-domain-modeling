"""Depth-first search pathfinding with backtracking."""

from __future__ import annotations

import time
from typing import Any, Dict, List, Sequence, Tuple

import numpy as np

from algorithms.grid_utils import PATH_VALUE, iter_neighbors, make_search_result, reconstruct_path


def solve_dfs(maze_matrix: np.ndarray, start_point: Sequence[int],
              end_point: Sequence[int]) -> Dict[str, Any]:
    """Find a path using an explicit stack.

    The returned path is ordered in visiting order, from start to end, and each
    consecutive pair of coordinates is adjacent. visited_order lists every
    expanded node in visiting order.
    """
    maze = np.asarray(maze_matrix)
    shape = maze.shape
    start: Tuple[int, int] = (int(start_point[0]), int(start_point[1]))
    end: Tuple[int, int] = (int(end_point[0]), int(end_point[1]))

    visited = np.zeros(shape, dtype=bool)
    parent: Dict[Tuple[int, int], Any] = {}
    visited_order: List[List[int]] = []
    found = False

    stack: List[Tuple[Tuple[int, int], Any]] = [(start, None)]
    t0 = time.perf_counter()
    while stack:
        node, par = stack.pop()
        if visited[node[0], node[1]]:
            continue
        visited[node[0], node[1]] = True
        parent[node] = par
        visited_order.append([node[0], node[1]])
        if node == end:
            found = True
            break
        for nb in iter_neighbors(node[0], node[1], shape):
            if maze[nb[0], nb[1]] == PATH_VALUE and not visited[nb[0], nb[1]]:
                stack.append((nb, node))
    elapsed = time.perf_counter() - t0

    path: List[List[int]] = []
    if found:
        path = list(reversed(reconstruct_path(parent, start, end)))
    return make_search_result(found, path, len(visited_order), elapsed, visited, visited_order)
