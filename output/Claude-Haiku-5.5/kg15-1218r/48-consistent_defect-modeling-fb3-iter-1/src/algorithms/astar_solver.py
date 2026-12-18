"""A* pathfinding with a admissible, consistent heuristic (optimal paths)."""

import heapq
import itertools
import math
import time

from .common import (
    build_result,
    failure_result,
    iter_neighbors,
    reconstruct_path,
    validate_search_inputs,
)

SUPPORTED_HEURISTICS = ("manhattan", "euclidean")


class AStarSolver:
    """A* search using a priority queue ordered by f = g + h.

    Attributes:
        priority_queue: heap of (f, g, tie_breaker, node) entries.
        heuristic: name of the heuristic in use ("manhattan" or "euclidean").
    """

    algorithm_name = "astar"

    def __init__(self, heuristic="manhattan"):
        if heuristic not in SUPPORTED_HEURISTICS:
            raise ValueError(f"unsupported heuristic {heuristic!r}")
        self.heuristic = heuristic
        self.priority_queue = []

    def _estimate(self, node, goal):
        d_row = abs(node[0] - goal[0])
        d_col = abs(node[1] - goal[1])
        if self.heuristic == "manhattan":
            return float(d_row + d_col)
        return math.hypot(d_row, d_col)

    def solve(self, maze_matrix, start_point, end_point):
        """Search for an optimal path from start to end.

        Returns a dict with keys: found_solution, path (end -> start),
        explored_nodes_count, path_length, search_time, error.
        """
        try:
            grid, start, end = validate_search_inputs(maze_matrix, start_point, end_point)
        except ValueError as exc:
            return failure_result(self.algorithm_name, str(exc))

        began = time.perf_counter()
        counter = itertools.count()
        g_score = {start: 0}
        parents = {start: None}
        closed = set()
        heap = [(self._estimate(start, end), 0, next(counter), start)]
        self.priority_queue = heap
        found = False

        while heap:
            _, _, _, node = heapq.heappop(heap)
            if node in closed:
                continue
            closed.add(node)
            if node == end:
                found = True
                break
            g_node = g_score[node]
            for neighbour in iter_neighbors(node, grid.shape):
                if grid[neighbour] != 0 or neighbour in closed:
                    continue
                tentative = g_node + 1
                if tentative < g_score.get(neighbour, math.inf):
                    g_score[neighbour] = tentative
                    parents[neighbour] = node
                    f_value = tentative + self._estimate(neighbour, end)
                    heapq.heappush(heap, (f_value, tentative, next(counter), neighbour))

        elapsed = time.perf_counter() - began
        path = reconstruct_path(parents, end) if found else []
        return build_result(self.algorithm_name, path, len(closed), elapsed)
