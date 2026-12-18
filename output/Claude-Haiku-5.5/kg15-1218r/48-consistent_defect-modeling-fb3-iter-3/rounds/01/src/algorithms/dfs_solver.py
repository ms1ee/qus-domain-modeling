"""Depth-first search pathfinding with backtracking."""

from __future__ import annotations

import time
from typing import Dict, List, Optional

import numpy as np

from algorithms.common import BaseSolver, Point, SearchResult, iter_open_neighbors


class DFSSolver(BaseSolver):
    """Stack-based depth-first search.

    The returned ``path`` is the discovered route ordered from the start
    point to the end point (first entry is the start, last is the end).
    It is continuous, consists only of path cells and is not necessarily
    the shortest. The visiting order of all explored nodes is returned in
    ``visited_order``.
    """

    name = "dfs"

    def solve(self, maze_matrix, start_point, end_point) -> SearchResult:
        maze, start, end = self._prepare(maze_matrix, start_point, end_point)
        started = time.perf_counter()
        rows, cols = maze.shape
        self.visited_matrix = np.zeros((rows, cols), dtype=bool)
        parents: Dict[Point, Optional[Point]] = {start: None}
        stack: List[Point] = [start]
        self.visited_matrix[start] = True
        order: List[List[int]] = []
        explored = 0
        peak = 1
        found = False

        while stack:
            node = stack.pop()  # the most recent frontier node is expanded first
            explored += 1
            order.append([node[0], node[1]])
            if node == end:
                found = True
                break
            for neighbor in iter_open_neighbors(maze, node):
                if not self.visited_matrix[neighbor]:
                    self.visited_matrix[neighbor] = True
                    parents[neighbor] = node
                    stack.append(neighbor)
            peak = max(peak, len(stack))

        result = self._finish(parents, end, found, explored, order, peak, started)
        # _finish builds the path end -> start; DFS reports it start -> end.
        result.path.reverse()
        return result
