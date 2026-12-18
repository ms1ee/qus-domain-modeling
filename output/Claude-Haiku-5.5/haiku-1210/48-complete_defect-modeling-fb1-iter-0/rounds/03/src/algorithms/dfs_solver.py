"""Depth-first search pathfinder using an explicit stack."""

from __future__ import annotations

import time
from typing import Any, Dict, List

import numpy as np

from algorithms._common import SearchResult, make_result, neighbors, prepare_search


class DFSSolver:
    """Stack-based depth-first search.

    Attributes:
        stack: Current DFS stack (popping acts as backtracking).
        visited: Boolean matrix of visited cells.
    """

    name = "dfs"

    def __init__(self) -> None:
        self.stack: List[Any] = []
        self.visited: np.ndarray = np.zeros((0, 0), dtype=bool)

    def solve(self, maze_matrix: Any, start_point: Any, end_point: Any) -> SearchResult:
        """Search for a path from start to end."""
        t0 = time.perf_counter()
        open_mask, start, end = prepare_search(maze_matrix, start_point, end_point)
        self.visited = np.zeros(open_mask.shape, dtype=bool)
        self.stack = [start]
        self.visited[start] = True
        parent: Dict[Any, Any] = {}
        explored = 0
        found = False
        while self.stack:
            node = self.stack.pop()
            explored += 1
            if node == end:
                found = True
                break
            for nb in neighbors(open_mask, node):
                if not self.visited[nb]:
                    self.visited[nb] = True
                    parent[nb] = node
                    self.stack.append(nb)
        return make_result(found, parent, start, end, explored, t0)
