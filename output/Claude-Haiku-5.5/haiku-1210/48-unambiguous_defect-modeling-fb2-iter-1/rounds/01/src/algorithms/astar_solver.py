"""A* path solver with a pluggable admissible heuristic."""

import heapq
import math

from .base_solver import BaseSolver
from .common import open_neighbors, reconstruct_path


class Heuristic:
    """Admissible heuristic for grid search with unit step costs.

    name: "manhattan" (default) or "euclidean".
    """

    MANHATTAN = "manhattan"
    EUCLIDEAN = "euclidean"
    NAMES = (MANHATTAN, EUCLIDEAN)

    def __init__(self, name=MANHATTAN):
        if name not in self.NAMES:
            raise ValueError(f"unknown heuristic {name!r}; supported: {', '.join(self.NAMES)}")
        self.name = name

    def __call__(self, a, b):
        dr = abs(a[0] - b[0])
        dc = abs(a[1] - b[1])
        if self.name == self.MANHATTAN:
            return float(dr + dc)
        return math.hypot(dr, dc)


class AStarSolver(BaseSolver):
    """Finds an optimal shortest path guided by a heuristic.

    With an admissible, consistent heuristic (Manhattan or Euclidean on a
    4-connected unit grid) the returned path length equals the BFS length.
    """

    algorithm_name = "astar"

    def __init__(self, heuristic=Heuristic.MANHATTAN):
        if isinstance(heuristic, str):
            heuristic = Heuristic(heuristic)
        self.heuristic = heuristic
        self.priority_queue = []

    def _search(self, grid, start, end):
        g_score = {start: 0}
        parents = {start: None}
        closed = set()
        counter = 0
        h_start = self.heuristic(start, end)
        self.priority_queue = [(h_start, h_start, counter, start)]
        explored = 0

        while self.priority_queue:
            _, _, _, node = heapq.heappop(self.priority_queue)
            if node in closed:
                continue
            closed.add(node)
            explored += 1
            if node == end:
                return reconstruct_path(parents, end), explored
            for neighbour in open_neighbors(grid, node):
                if neighbour in closed:
                    continue
                tentative = g_score[node] + 1
                if neighbour not in g_score or tentative < g_score[neighbour]:
                    g_score[neighbour] = tentative
                    parents[neighbour] = node
                    h = self.heuristic(neighbour, end)
                    counter += 1
                    heapq.heappush(self.priority_queue, (tentative + h, h, counter, neighbour))
        return None, explored
