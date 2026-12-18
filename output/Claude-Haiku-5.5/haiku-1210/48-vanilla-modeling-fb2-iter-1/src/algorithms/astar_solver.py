"""A* pathfinding with a Manhattan distance heuristic."""

import heapq
import itertools
import time

from common import make_result, normalize_point, open_neighbors, reconstruct_path


def manhattan(a, b):
    """Manhattan distance between two [row, col] nodes."""
    return abs(a[0] - b[0]) + abs(a[1] - b[1])


class AStarSolver:
    """Best-first search using f = g + h with an admissible, consistent heuristic."""

    algorithm = "astar"
    heuristic = "manhattan"

    def __init__(self):
        self.open_set = []

    def solve(self, maze_matrix, start_point, end_point):
        start = tuple(normalize_point(start_point, "start_point"))
        end = tuple(normalize_point(end_point, "end_point"))
        began = time.perf_counter()

        g_score = {start: 0}
        parent = {}
        closed = set()
        counter = itertools.count()
        h_start = manhattan(start, end)
        self.open_set = [(h_start, h_start, next(counter), start)]
        explored = 0
        found = False

        while self.open_set:
            _, _, _, node = heapq.heappop(self.open_set)
            if node in closed:
                continue
            closed.add(node)
            explored += 1
            if node == end:
                found = True
                break
            g_node = g_score[node]
            for nb in open_neighbors(maze_matrix, node[0], node[1]):
                if nb in closed:
                    continue
                tentative = g_node + 1
                if tentative < g_score.get(nb, float("inf")):
                    g_score[nb] = tentative
                    parent[nb] = node
                    h_val = manhattan(nb, end)
                    heapq.heappush(self.open_set, (tentative + h_val, h_val, next(counter), nb))

        elapsed = time.perf_counter() - began
        path = reconstruct_path(parent, start, end) if found else []
        return make_result(self.algorithm, found, path, explored, elapsed)
