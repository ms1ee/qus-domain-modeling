"""Breadth-first search pathfinding, guaranteeing a shortest path."""

from __future__ import annotations

import time
from collections import deque
from typing import Any, Dict, List, Sequence, Tuple

import numpy as np

from algorithms.grid_utils import PATH_VALUE, iter_neighbors, make_search_result, reconstruct_path


def solve_bfs(maze_matrix: np.ndarray, start_point: Sequence[int],
              end_point: Sequence[int]) -> Dict[str, Any]:
    """Find a shortest path using a FIFO queue.

    The returned path is ordered from end to start.
    """
    maze = np.asarray(maze_matrix)
    shape = maze.shape
    start: Tuple[int, int] = (int(start_point[0]), int(start_point[1]))
    end: Tuple[int, int] = (int(end_point[0]), int(end_point[1]))

    visited = np.zeros(shape, dtype=bool)
    parent: Dict[Tuple[int, int], Any] = {}
    visited_order: List[List[int]] = []
    found = False

    queue = deque([start])
    visited[start[0], start[1]] = True
    t0 = time.perf_counter()
    while queue:
        node = queue.popleft()
        visited_order.append([node[0], node[1]])
        if node == end:
            found = True
            break
        for nb in iter_neighbors(node[0], node[1], shape):
            if not visited[nb[0], nb[1]] and maze[nb[0], nb[1]] == PATH_VALUE:
                visited[nb[0], nb[1]] = True
                parent[nb] = node
                queue.append(nb)
    elapsed = time.perf_counter() - t0

    path = reconstruct_path(parent, start, end) if found else []
    return make_search_result(found, path, len(visited_order), elapsed, visited, visited_order)
