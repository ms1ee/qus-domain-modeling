"""A* search solver (optimal and heuristic-guided)."""

import heapq
import itertools
import math
import time

from algorithms.common import (build_result, open_neighbors, prepare_search,
                               reconstruct_path, to_open_map)


class AStarSolver:
    """A* search using f = g + h with a Manhattan or Euclidean heuristic.

    Both heuristics are consistent for 4-connected grids, so the returned
    path is optimal and has the same length as the BFS path.
    """

    algorithm_name = "astar"
    SUPPORTED_HEURISTICS = ("manhattan", "euclidean")

    def __init__(self, heuristic="manhattan"):
        if heuristic not in self.SUPPORTED_HEURISTICS:
            raise ValueError(
                f"unsupported heuristic '{heuristic}'; expected one of: "
                f"{', '.join(self.SUPPORTED_HEURISTICS)}"
            )
        self.heuristic = heuristic

    def _estimate(self, node, end):
        d_row = abs(node[0] - end[0])
        d_col = abs(node[1] - end[1])
        if self.heuristic == "manhattan":
            return d_row + d_col
        return math.hypot(d_row, d_col)

    def solve(self, maze_matrix, start_point, end_point):
        grid, start, end = prepare_search(maze_matrix, start_point, end_point)
        open_map = to_open_map(grid)

        began = time.perf_counter()
        g_cost = {start: 0}
        parent = {start: None}
        closed = set()
        counter = itertools.count()
        h_start = self._estimate(start, end)
        heap = [(h_start, h_start, next(counter), start)]
        explored = 0
        found = False
        while heap:
            _, _, _, node = heapq.heappop(heap)
            if node in closed:
                continue
            closed.add(node)
            explored += 1
            if node == end:
                found = True
                break
            for neighbour in open_neighbors(open_map, node[0], node[1]):
                if neighbour in closed:
                    continue
                tentative = g_cost[node] + 1
                if neighbour not in g_cost or tentative < g_cost[neighbour]:
                    g_cost[neighbour] = tentative
                    parent[neighbour] = node
                    h_value = self._estimate(neighbour, end)
                    heapq.heappush(heap, (tentative + h_value, h_value, next(counter), neighbour))
        elapsed = time.perf_counter() - began

        path = reconstruct_path(parent, end) if found else []
        result = build_result(self.algorithm_name, found, path, explored, elapsed)
        result["heuristic"] = self.heuristic
        return result
