"""Breadth-first search pathfinding (shortest path on unweighted grids)."""

from __future__ import annotations

import time
from collections import deque
from typing import Deque, Dict, List, Optional

import numpy as np

from algorithms.common import BaseSolver, Point, SearchResult, iter_open_neighbors


class BFSSolver(BaseSolver):
    """Queue-based breadth-first search that guarantees the shortest path."""

    name = "bfs"

    def solve(self, maze_matrix, start_point, end_point) -> SearchResult:
        maze, start, end = self._prepare(maze_matrix, start_point, end_point)
        started = time.perf_counter()
        rows, cols = maze.shape
        self.visited_matrix = np.zeros((rows, cols), dtype=bool)
        parents: Dict[Point, Optional[Point]] = {start: None}
        queue: Deque[Point] = deque([start])
        self.visited_matrix[start] = True
        order: List[List[int]] = []
        explored = 0
        peak = 1
        found = False

        while queue:
            node = queue.popleft()
            explored += 1
            order.append([node[0], node[1]])
            if node == end:
                found = True
                break
            for neighbor in iter_open_neighbors(maze, node):
                if not self.visited_matrix[neighbor]:
                    self.visited_matrix[neighbor] = True
                    parents[neighbor] = node
                    queue.append(neighbor)
            peak = max(peak, len(queue))

        return self._finish(parents, end, found, explored, order, peak, started)
