"""A* pathfinding with a Manhattan-distance heuristic."""

from __future__ import annotations

import heapq
import itertools
import time
from typing import Dict, List, Optional, Set

import numpy as np

from algorithms.common import BaseSolver, Point, SearchResult, iter_open_neighbors


def manhattan_distance(a: Point, b: Point) -> int:
    """Admissible and consistent heuristic for 4-connected grids."""
    return abs(a[0] - b[0]) + abs(a[1] - b[1])


class AStarSolver(BaseSolver):
    """Heuristic best-first search returning an optimal path.

    Priority key is (f = g + h, h, insertion counter); ties prefer nodes
    closer to the goal. The heuristic is consistent, so a closed set is safe.
    """

    name = "astar"
    heuristic = "manhattan"

    def solve(self, maze_matrix, start_point, end_point) -> SearchResult:
        maze, start, end = self._prepare(maze_matrix, start_point, end_point)
        started = time.perf_counter()
        rows, cols = maze.shape
        self.visited_matrix = np.zeros((rows, cols), dtype=bool)
        counter = itertools.count()
        h_start = manhattan_distance(start, end)
        heap: List = [(h_start, h_start, next(counter), start)]
        g_score: Dict[Point, int] = {start: 0}
        parents: Dict[Point, Optional[Point]] = {start: None}
        closed: Set[Point] = set()
        order: List[List[int]] = []
        explored = 0
        peak = 1
        found = False

        while heap:
            _, _, _, node = heapq.heappop(heap)
            if node in closed:
                continue
            closed.add(node)
            self.visited_matrix[node] = True
            explored += 1
            order.append([node[0], node[1]])
            if node == end:
                found = True
                break
            for neighbor in iter_open_neighbors(maze, node):
                if neighbor in closed:
                    continue
                tentative_g = g_score[node] + 1
                if neighbor not in g_score or tentative_g < g_score[neighbor]:
                    g_score[neighbor] = tentative_g
                    parents[neighbor] = node
                    h = manhattan_distance(neighbor, end)
                    heapq.heappush(heap, (tentative_g + h, h, next(counter), neighbor))
            peak = max(peak, len(heap))

        return self._finish(parents, end, found, explored, order, peak, started)
