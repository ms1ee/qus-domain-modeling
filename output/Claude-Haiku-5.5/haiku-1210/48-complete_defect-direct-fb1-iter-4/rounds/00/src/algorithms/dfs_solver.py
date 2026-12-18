"""Depth-first search pathfinding."""

from __future__ import annotations

import time
from typing import Any

from algorithms.common import make_result, open_neighbors, prepare_search, reconstruct_path


def solve_dfs(maze_matrix: Any, start_point: Any, end_point: Any) -> dict:
    """Find a path with stack-based depth-first search.

    The stack holds the frontier; visited nodes are marked when pushed and a
    parent map records how each node was reached so the path can be rebuilt
    by backtracking from the end point. The path found is not guaranteed to be
    the shortest.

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
    stack = [s]
    visited[s[0]][s[1]] = True
    explored = 0
    found = False

    while stack:
        node = stack.pop()
        explored += 1
        if node == target:
            found = True
            break
        for nr, nc in open_neighbors(node[0], node[1], grid, rows, cols):
            if not visited[nr][nc]:
                visited[nr][nc] = True
                parent[(nr, nc)] = node
                stack.append((nr, nc))

    elapsed = time.perf_counter() - t0
    path = reconstruct_path(parent, s, target) if found else []
    return make_result("dfs", found, path, explored, elapsed)
