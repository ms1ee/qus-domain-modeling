"""Depth-first search pathfinding."""
from __future__ import annotations

import time
from typing import Any, Dict, List

import numpy as np

from utils.grid_utils import (
    build_search_result,
    open_neighbors,
    prepare_search_inputs,
    reconstruct_path,
)


class DFSSolver:
    """Stack-based depth-first search. Fast for single-path mazes, low memory."""

    def __init__(self) -> None:
        self.stack: List = []
        self.visited = None

    def solve(self, maze_matrix: Any, start_point: Any, end_point: Any) -> Dict[str, Any]:
        """Search for a path. Returns a standard search result dictionary."""
        started = time.perf_counter()
        try:
            maze, start, end = prepare_search_inputs(maze_matrix, start_point, end_point)
        except (TypeError, ValueError) as exc:
            return build_search_result(False, [], 0, time.perf_counter() - started, error=str(exc))

        self.visited = np.zeros(maze.shape, dtype=bool)
        self.stack = [start]
        parents = {start: None}
        explored = 0
        found = False
        while self.stack:
            node = self.stack.pop()
            if self.visited[node]:
                continue
            self.visited[node] = True
            explored += 1
            if node == end:
                found = True
                break
            for nb in open_neighbors(maze, node):
                if not self.visited[nb]:
                    if nb not in parents:
                        parents[nb] = node
                    self.stack.append(nb)

        path = reconstruct_path(parents, end) if found else []
        return build_search_result(found, path, explored, time.perf_counter() - started)
