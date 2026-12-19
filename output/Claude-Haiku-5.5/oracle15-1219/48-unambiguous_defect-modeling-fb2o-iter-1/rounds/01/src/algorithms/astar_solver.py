"""A* path finding with a Manhattan distance heuristic."""

import heapq
import itertools
import time

import numpy as np

from algorithms.base import build_result, iter_open_neighbors, prepare_search, reconstruct_path


class AStarSolver:
    """Finds an optimal path with A* search.

    Attributes:
        priority_queue (list): the binary heap of (f, tie_breaker, node) entries.
        heuristic (str): name of the heuristic in use ("manhattan").
    """

    def __init__(self):
        self.priority_queue = []
        self.heuristic = "manhattan"

    @staticmethod
    def _manhattan(node, goal):
        return abs(node[0] - goal[0]) + abs(node[1] - goal[1])

    def solve(self, maze_matrix, start_point, end_point):
        """Search for an optimal (shortest) path.

        Returns:
            dict: found_solution, path ([row, col] list), explored_nodes_count,
                  path_length (number of cells on the path), search_time (seconds).
        """
        grid, start, end = prepare_search(maze_matrix, start_point, end_point)
        closed = np.zeros(grid.shape, dtype=bool)
        g_score = {start: 0}
        parents = {start: None}
        counter = itertools.count()
        self.priority_queue = []
        heapq.heappush(self.priority_queue, (self._manhattan(start, end), next(counter), start))
        explored = 0
        found = False

        began = time.perf_counter()
        while self.priority_queue:
            _, _, node = heapq.heappop(self.priority_queue)
            if closed[node]:
                continue
            closed[node] = True
            explored += 1
            if node == end:
                found = True
                break
            for neighbour in iter_open_neighbors(grid, node[0], node[1]):
                if closed[neighbour]:
                    continue
                tentative_g = g_score[node] + 1
                if neighbour not in g_score or tentative_g < g_score[neighbour]:
                    g_score[neighbour] = tentative_g
                    parents[neighbour] = node
                    f_score = tentative_g + self._manhattan(neighbour, end)
                    heapq.heappush(self.priority_queue, (f_score, next(counter), neighbour))
        elapsed = time.perf_counter() - began

        path = reconstruct_path(parents, start, end) if found else []
        return build_result(path, explored, elapsed)
