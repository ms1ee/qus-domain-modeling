"""A* pathfinder with a Manhattan-distance heuristic."""

import heapq
import itertools
import time

import numpy as np

from .grid_utils import build_result, open_neighbors, reconstruct_path


class AStarSolver:
    """Find an optimal path using A* with a consistent heuristic.

    Attributes:
        visited: boolean matrix of expanded (closed) nodes.
        open_set: the priority queue (min-heap) of frontier entries.
        heuristic: name of the heuristic function in use.
    """

    def __init__(self, heuristic="manhattan"):
        if heuristic != "manhattan":
            raise ValueError(f"unsupported heuristic '{heuristic}'")
        self.heuristic = heuristic
        self.visited = None
        self.open_set = []

    @staticmethod
    def _manhattan(a, b):
        return abs(a[0] - b[0]) + abs(a[1] - b[1])

    def solve(self, maze_matrix, start, end):
        """Search from ``start`` to ``end``; inputs must already be validated."""
        mask = maze_matrix == 0
        height, width = mask.shape
        self.visited = np.zeros((height, width), dtype=bool)
        closed = np.zeros((height, width), dtype=bool)
        g_score = {start: 0}
        parent = {}
        counter = itertools.count()
        self.open_set = [(self._manhattan(start, end), 0, next(counter), start)]

        explored = 0
        found = False
        began = time.perf_counter()
        while self.open_set:
            _, g_cost, _, node = heapq.heappop(self.open_set)
            if closed[node]:
                continue
            closed[node] = True
            self.visited[node] = True
            explored += 1
            if node == end:
                found = True
                break
            for neighbour in open_neighbors(mask, node):
                if closed[neighbour]:
                    continue
                tentative = g_cost + 1
                if tentative < g_score.get(neighbour, float("inf")):
                    g_score[neighbour] = tentative
                    parent[neighbour] = node
                    priority = tentative + self._manhattan(neighbour, end)
                    heapq.heappush(self.open_set, (priority, tentative, next(counter), neighbour))
        elapsed = time.perf_counter() - began

        nodes = reconstruct_path(parent, start, end) if found else []
        return build_result(found, nodes, explored, elapsed)
