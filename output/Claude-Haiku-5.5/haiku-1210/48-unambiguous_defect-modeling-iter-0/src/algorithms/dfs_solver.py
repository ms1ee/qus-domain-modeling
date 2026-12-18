"""Depth-first search pathfinding."""

from __future__ import annotations

import time
from typing import Any, Dict

import numpy as np

from algorithms.common import make_result, open_neighbors, prepare_search, reconstruct_path


class DFSSolver:
    """Find a path with an explicit stack. Fast and memory-light, but not necessarily shortest."""

    algorithm_name = "dfs"

    def __init__(self) -> None:
        self.stack: list = []
        self.visited_matrix: np.ndarray | None = None

    def solve(self, maze_matrix: Any, start_point: Any, end_point: Any) -> Dict[str, Any]:
        """Search from start to end and return a standard result dictionary."""
        walls, start, end = prepare_search(maze_matrix, start_point, end_point)
        began = time.perf_counter()

        visited = np.zeros(walls.shape, dtype=bool)
        parents: Dict[tuple, Any] = {start: None}
        stack = [start]
        self.stack = stack
        visited[start] = True
        explored = 0
        found = False

        while stack:
            node = stack.pop()
            explored += 1
            if node == end:
                found = True
                break
            for neighbour in open_neighbors(walls, node[0], node[1]):
                if not visited[neighbour]:
                    visited[neighbour] = True
                    parents[neighbour] = node
                    stack.append(neighbour)

        elapsed = time.perf_counter() - began
        self.visited_matrix = visited
        path = reconstruct_path(parents, end) if found else []
        return make_result(found, path, explored, elapsed)
