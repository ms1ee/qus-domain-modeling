"""A* pathfinder using a priority queue and an admissible heuristic."""

import heapq
import itertools
import math
import time

import numpy as np

from algorithms.common import PathResult, neighbors_of, reconstruct_path

HEURISTIC_NAMES = ("manhattan", "euclidean")


class AStarSolver:
    """Finds an optimal shortest path guided by a heuristic.

    Both supported heuristics are admissible and consistent for unit-cost
    4-connected grids, so the returned path is optimal.
    """

    def __init__(self, heuristic="manhattan"):
        name = str(heuristic).lower()
        if name not in HEURISTIC_NAMES:
            raise ValueError(
                f"unknown heuristic '{heuristic}'; choose from {', '.join(HEURISTIC_NAMES)}"
            )
        self.heuristic = name
        self.visit_status = None
        self.priority_queue = []

    def _estimate(self, node, end):
        d_row = abs(node[0] - end[0])
        d_col = abs(node[1] - end[1])
        if self.heuristic == "manhattan":
            return float(d_row + d_col)
        return math.hypot(d_row, d_col)

    def solve(self, maze_matrix, start_point, end_point):
        """Search for an optimal path from start_point to end_point.

        Returns a PathResult.
        """
        maze = np.asarray(maze_matrix)
        start = (int(start_point[0]), int(start_point[1]))
        end = (int(end_point[0]), int(end_point[1]))

        started = time.perf_counter()
        self.visit_status = np.zeros(maze.shape, dtype=bool)  # closed set
        counter = itertools.count()
        start_h = self._estimate(start, end)
        self.priority_queue = [(start_h, start_h, next(counter), start)]
        g_score = {start: 0}
        parent = {start: None}
        explored = 0
        found = False

        while self.priority_queue:
            _, _, _, node = heapq.heappop(self.priority_queue)
            if self.visit_status[node]:
                continue
            self.visit_status[node] = True
            explored += 1
            if node == end:
                found = True
                break
            for neighbor in neighbors_of(maze, node):
                if self.visit_status[neighbor]:
                    continue
                tentative = g_score[node] + 1
                if tentative < g_score.get(neighbor, float("inf")):
                    g_score[neighbor] = tentative
                    parent[neighbor] = node
                    h_value = self._estimate(neighbor, end)
                    heapq.heappush(
                        self.priority_queue,
                        (tentative + h_value, h_value, next(counter), neighbor),
                    )

        elapsed = time.perf_counter() - started
        path = reconstruct_path(parent, start, end) if found else []
        return PathResult(
            path=path,
            nodes_explored=explored,
            search_time=elapsed,
            path_length=len(path),
            found=found,
        )
