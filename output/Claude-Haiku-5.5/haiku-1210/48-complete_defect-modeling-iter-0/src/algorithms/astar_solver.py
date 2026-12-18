"""A* pathfinder with Manhattan distance heuristic."""
import heapq
import itertools

import numpy as np

from algorithms.base_solver import BaseSolver, open_neighbors, reconstruct_path


def manhattan(a, b):
    """Manhattan distance between two [row, column] coordinates."""
    return abs(a[0] - b[0]) + abs(a[1] - b[1])


class AStarSolver(BaseSolver):
    """A* search. Finds an optimal path (same length as BFS) with fewer explored nodes."""

    algorithm_name = "astar"
    heuristic = "manhattan"

    def _search(self, maze, start, end):
        rows, cols = maze.shape
        g_scores = np.full((rows, cols), np.inf)
        closed = np.zeros((rows, cols), dtype=bool)
        g_scores[start] = 0.0
        parents = {start: None}
        counter = itertools.count()

        h0 = manhattan(start, end)
        open_set = [(h0, h0, next(counter), start)]
        explored = 0

        while open_set:
            _, _, _, node = heapq.heappop(open_set)
            if closed[node]:
                continue
            closed[node] = True
            explored += 1
            if node == end:
                return True, reconstruct_path(parents, end), explored

            g_node = g_scores[node]
            for nb in open_neighbors(maze, node):
                tentative = g_node + 1.0
                if tentative < g_scores[nb]:
                    g_scores[nb] = tentative
                    parents[nb] = node
                    h = manhattan(nb, end)
                    heapq.heappush(open_set, (tentative + h, h, next(counter), nb))

        return False, [], explored
