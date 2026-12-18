"""Depth-first search pathfinding."""
from __future__ import annotations

import time
from typing import Any, Dict

import numpy as np

from algorithms.common import Cell, open_neighbors, reconstruct_path


def solve(maze: np.ndarray, start: Cell, end: Cell) -> Dict[str, Any]:
    """Find a path with stack-based depth-first search.

    The stack provides backtracking: when a branch is exhausted the search
    returns to the most recent node with unexplored neighbours. Parent links
    allow the discovered path to be reconstructed.
    """
    began = time.perf_counter()
    visited = np.zeros(maze.shape, dtype=bool)
    parent = {start: None}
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

    path = reconstruct_path(parent, start, end) if found else []
    return {
        "found_solution": found,
        "path": path,
        "explored_nodes_count": explored,
        "path_length": len(path),
        "search_time": time.perf_counter() - began,
    }
