"""A* pathfinding with a Manhattan distance heuristic."""

import heapq
import math

from maze_common import BaseSolver, open_neighbors, reconstruct_path


class AStarSolver(BaseSolver):
    """Heuristic best-first search returning an optimal-length path."""

    name = "astar"
    heuristic = "manhattan"

    def __init__(self):
        self.priority_queue = []

    @staticmethod
    def heuristic_distance(cell, goal):
        """Manhattan distance, admissible and consistent on 4-connected grids."""
        return abs(cell[0] - goal[0]) + abs(cell[1] - goal[1])

    def _search(self, grid, start, end):
        g_score = {start: 0}
        parent = {start: None}
        closed = set()
        counter = 0
        heap = [(self.heuristic_distance(start, end), 0, counter, start)]
        self.priority_queue = heap
        explored = 0
        while heap:
            _f, _g, _cnt, cur = heapq.heappop(heap)
            if cur in closed:
                continue
            closed.add(cur)
            explored += 1
            if cur == end:
                return reconstruct_path(parent, end), explored
            for nb in open_neighbors(grid, cur):
                if nb in closed:
                    continue
                tentative = g_score[cur] + 1
                if tentative < g_score.get(nb, math.inf):
                    g_score[nb] = tentative
                    parent[nb] = cur
                    counter += 1
                    heapq.heappush(
                        heap,
                        (tentative + self.heuristic_distance(nb, end), tentative, counter, nb),
                    )
        return [], explored
