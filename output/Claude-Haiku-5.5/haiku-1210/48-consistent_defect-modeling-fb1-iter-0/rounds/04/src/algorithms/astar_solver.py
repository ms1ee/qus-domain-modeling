"""A* search solver with a Manhattan-distance heuristic."""

from __future__ import annotations

import heapq
import itertools

import numpy as np

from algorithms.common import DIRECTIONS, reconstruct_path, run_search


class AStarSolver:
    """Finds an optimal shortest path using heuristic-guided best-first search."""

    ALGORITHM = "astar"
    HEURISTIC = "manhattan"
    SPACE_COMPLEXITY = (
        "O(V) memory: priority queue, cost map and closed set; "
        "guarantees an optimal path with fewer expansions than BFS in open mazes"
    )

    def solve(self, maze_matrix, start_point, end_point) -> dict:
        """Return a result dict (see common.build_result)."""
        return run_search(self.ALGORITHM, maze_matrix, start_point, end_point, self._search)

    def heuristic(self, node, end) -> int:
        """Manhattan distance; admissible and consistent for unit-cost grids."""
        return abs(node[0] - end[0]) + abs(node[1] - end[1])

    def _search(self, maze: np.ndarray, start, end):
        rows, cols = maze.shape
        g_cost = {start: 0}
        parent = {start: None}
        closed = set()
        order = []
        counter = itertools.count()
        # Heap entries: (f, -g, tie_breaker, node). Ties on f prefer larger g,
        # i.e. nodes closer to the goal, which avoids unnecessary expansions.
        heap = [(self.heuristic(start, end), 0, next(counter), start)]
        found = False
        while heap:
            _, neg_g, _, node = heapq.heappop(heap)
            if node in closed:
                continue
            closed.add(node)
            order.append(node)
            if node == end:
                found = True
                break
            g = -neg_g
            r, c = node
            for dr, dc in DIRECTIONS:
                nb = (r + dr, c + dc)
                nr, nc = nb
                if not (0 <= nr < rows and 0 <= nc < cols):
                    continue
                if maze[nr, nc] != 0 or nb in closed:
                    continue
                new_g = g + 1
                if new_g < g_cost.get(nb, float("inf")):
                    g_cost[nb] = new_g
                    parent[nb] = node
                    f = new_g + self.heuristic(nb, end)
                    heapq.heappush(heap, (f, -new_g, next(counter), nb))
        if not found:
            return False, [], order
        return True, reconstruct_path(parent, end), order
