"""A* pathfinding with a Manhattan distance heuristic."""

import heapq
import itertools
import math

from .base_solver import BaseSolver, open_neighbors, reconstruct_path


def manhattan(a, b):
    """Manhattan distance heuristic between two [row, column] cells."""
    return abs(a[0] - b[0]) + abs(a[1] - b[1])


class AStarSolver(BaseSolver):
    """Finds an optimal shortest path using f = g + h with an admissible, consistent heuristic."""

    name = "astar"
    space_complexity = (
        "O(V): priority queue plus g-score/parent maps; overhead of heap operations")

    heuristic_type = "manhattan"

    def _search(self, grid, start, end):
        g_score = {start: 0}
        parent = {start: None}
        closed = set()
        order = []
        counter = itertools.count()
        h0 = manhattan(start, end)
        heap = [(h0, h0, next(counter), start)]

        while heap:
            _, _, _, node = heapq.heappop(heap)
            if node in closed:
                continue
            closed.add(node)
            order.append(node)
            if node == end:
                return reconstruct_path(parent, end), len(order), order

            g_node = g_score[node]
            for nb in open_neighbors(grid, node):
                if nb in closed:
                    continue
                tentative = g_node + 1
                if tentative < g_score.get(nb, math.inf):
                    g_score[nb] = tentative
                    parent[nb] = node
                    h = manhattan(nb, end)
                    heapq.heappush(heap, (tentative + h, h, next(counter), nb))

        return None, len(order), order
