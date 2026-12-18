"""A* heuristic search path finding."""

import heapq
import itertools
import math
import time

from maze_utils import OPEN, euclidean_or_manhattan, neighbors, prepare_search, \
    reconstruct_path, search_result


class AStarSolver:
    """A* search with Manhattan (default) or Euclidean heuristic.

    Attributes:
        priority_queue: heap of (f_score, tie_breaker, node) tuples.
        g_scores: dict of best known actual cost from the start.
        heuristic_type: "manhattan" or "euclidean".
    """

    ALGORITHM = "astar"
    HEURISTICS = ("manhattan", "euclidean")

    def __init__(self, heuristic_type="manhattan"):
        if heuristic_type not in self.HEURISTICS:
            raise ValueError(
                f"Unknown heuristic {heuristic_type!r}; choose one of {self.HEURISTICS}.")
        self.heuristic_type = heuristic_type
        self.priority_queue = []
        self.g_scores = {}

    def heuristic(self, node, goal):
        """Estimate the remaining cost from node to goal."""
        return euclidean_or_manhattan(node, goal, self.heuristic_type)

    def solve(self, maze_matrix, start_point, end_point):
        """Find an optimal path from start to end.

        Returns:
            dict with keys found_solution, path, explored_nodes_count,
            path_length, search_time, algorithm and error.
        """
        arr, start, end, error = prepare_search(maze_matrix, start_point, end_point)
        if error:
            return search_result(self.ALGORITHM, False, [], 0, 0.0, error)

        t0 = time.perf_counter()
        rows, cols = arr.shape
        counter = itertools.count()
        self.g_scores = {start: 0}
        parent = {start: None}
        closed = set()
        self.priority_queue = [(self.heuristic(start, end), next(counter), start)]
        explored = 0
        found = False

        while self.priority_queue:
            _, _, node = heapq.heappop(self.priority_queue)
            if node in closed:
                continue
            closed.add(node)
            explored += 1
            if node == end:
                found = True
                break
            g = self.g_scores[node]
            for nb in neighbors(node, rows, cols):
                if arr[nb] != OPEN or nb in closed:
                    continue
                tentative = g + 1
                if tentative < self.g_scores.get(nb, math.inf):
                    self.g_scores[nb] = tentative
                    parent[nb] = node
                    heapq.heappush(
                        self.priority_queue,
                        (tentative + self.heuristic(nb, end), next(counter), nb))

        path = reconstruct_path(parent, end) if found else []
        elapsed = time.perf_counter() - t0
        return search_result(self.ALGORITHM, found, path, explored, elapsed)
