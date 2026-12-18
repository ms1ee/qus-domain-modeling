"""Breadth-first search pathfinding (shortest path on unit-cost grids)."""

from __future__ import annotations

import time
from collections import deque
from typing import Any

from algorithms.common import make_result, open_neighbors, prepare_search, reconstruct_path


def solve_bfs(maze_matrix: Any, start_point: Any, end_point: Any) -> dict:
    """Find the shortest path with queue-based breadth-first search.

    Returns a dict with keys: algorithm, found_solution, path, explored_nodes_count,
    path_length (number of steps), search_time (seconds), error.
    Raises ValueError for invalid inputs.
    """
    grid, rows, cols, start, end = prepare_search(maze_matrix, start_point, end_point)
    s = (start[0], start[1])
    target = (end[0], end[1])

    t0 = time.perf_counter()
    visited = [[False] * cols for _ in range(rows)]
    parent = {}
    queue = deque([s])
    visited[s[0]][s[1]] = True
    explored = 0
    found = False

    while queue:
        node = queue.popleft()
        explored += 1
        if node == target:
            found = True
            break
        for nr, nc in open_neighbors(node[0], node[1], grid, rows, cols):
            if not visited[nr][nc]:
                visited[nr][nc] = True
                parent[(nr, nc)] = node
                queue.append((nr, nc))

    elapsed = time.perf_counter() - t0
    path = reconstruct_path(parent, s, target) if found else []
    return make_result("bfs", found, path, explored, elapsed)
