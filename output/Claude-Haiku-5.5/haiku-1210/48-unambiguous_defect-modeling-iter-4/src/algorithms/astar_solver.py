"""A* pathfinding with a Manhattan-distance heuristic."""

import heapq
import itertools
import time

import numpy as np

from grid_utils import SearchResult, make_result, neighbors, validate_search_inputs


class AStarSolver:
    """Finds an optimal shortest path using a priority queue and heuristic."""

    def __init__(self):
        self.visit_status = None  # 0 = unseen, 1 = on open list, 2 = closed
        self.priority_queue = []
        self.heuristic = "manhattan"

    @staticmethod
    def manhattan(node, goal):
        """Manhattan distance heuristic (admissible for 4-connected unit-cost grids)."""
        return abs(node[0] - goal[0]) + abs(node[1] - goal[1])

    def solve(self, maze_matrix, start_point, end_point):
        """Search for an optimal path from start_point to end_point.

        Returns:
            SearchResult with path, nodes explored (expanded), search time and path length.
        """
        start, end, error = validate_search_inputs(maze_matrix, start_point, end_point)
        if error is not None:
            return SearchResult(path=[], nodes_explored=0, search_time=0.0,
                                path_length=0, found=False, error=error)
        t0 = time.perf_counter()
        rows, cols = maze_matrix.shape
        self.visit_status = np.zeros((rows, cols), dtype=np.uint8)
        counter = itertools.count()
        g_score = {start: 0}
        parents = {start: None}
        h0 = self.manhattan(start, end)
        self.priority_queue = [(h0, h0, next(counter), start)]
        self.visit_status[start] = 1
        explored = 0
        found = False
        while self.priority_queue:
            _, _, _, node = heapq.heappop(self.priority_queue)
            if self.visit_status[node] == 2:
                continue
            self.visit_status[node] = 2
            explored += 1
            if node == end:
                found = True
                break
            g = g_score[node]
            for nb in neighbors(maze_matrix, node[0], node[1]):
                if self.visit_status[nb] == 2:
                    continue
                tentative = g + 1
                if nb not in g_score or tentative < g_score[nb]:
                    g_score[nb] = tentative
                    parents[nb] = node
                    h = self.manhattan(nb, end)
                    heapq.heappush(self.priority_queue, (tentative + h, h, next(counter), nb))
                    self.visit_status[nb] = 1
        return make_result(found, parents, end, explored, t0)
