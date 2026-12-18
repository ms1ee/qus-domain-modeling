"""Breadth-first search pathfinding (shortest path on unweighted grids)."""
from __future__ import annotations

import time
from collections import deque
from typing import Any, Dict

import numpy as np

from algorithms.common import Cell, open_neighbors, reconstruct_path


def solve(maze: np.ndarray, start: Cell, end: Cell) -> Dict[str, Any]:
    """Find the shortest path using a FIFO queue expanding layer by layer."""
    began = time.perf_counter()
    visited = np.zeros(maze.shape, dtype=bool)
    parent = {start: None}
    queue = deque([start])
    visited[start] = True
    explored = 0
    found = False

    while queue:
        node = queue.popleft()
        explored += 1
        if node == end:
            found = True
            break
        for nb in open_neighbors(maze, node):
            if not visited[nb]:
                visited[nb] = True
                parent[nb] = node
                queue.append(nb)

    path = reconstruct_path(parent, start, end) if found else []
    return {
        "found_solution": found,
        "path": path,
        "explored_nodes_count": explored,
        "path_length": len(path),
        "search_time": time.perf_counter() - began,
    }
