"""A* path finding with admissible heuristics (optimal on unit-cost grids)."""

import heapq
import itertools
import math
from time import perf_counter

import numpy as np

from .common import make_search_result, passable_neighbors, prepare_search_inputs, reconstruct_path


def manhattan_distance(a, b):
    """Manhattan distance between two grid nodes."""
    return abs(a[0] - b[0]) + abs(a[1] - b[1])


def euclidean_distance(a, b):
    """Euclidean distance between two grid nodes."""
    return math.hypot(a[0] - b[0], a[1] - b[1])


HEURISTICS = {
    "manhattan": manhattan_distance,
    "euclidean": euclidean_distance,
}


class AStarSolver:
    """Finds an optimal path using a priority queue ordered by f = g + h."""

    algorithm_name = "astar"

    def __init__(self, heuristic="manhattan"):
        if heuristic not in HEURISTICS:
            raise ValueError(
                f"unsupported heuristic {heuristic!r}; choose from {sorted(HEURISTICS)}"
            )
        self.heuristic = heuristic
        self.priority_queue = []
        self.visited = None

    def solve(self, maze_matrix, start_point, end_point):
        """Return a dict with path, nodes_explored, search_time, path_length, found."""
        maze, start, end = prepare_search_inputs(maze_matrix, start_point, end_point)
        h_func = HEURISTICS[self.heuristic]
        began = perf_counter()
        visited = np.zeros(maze.shape, dtype=bool)
        closed = np.zeros(maze.shape, dtype=bool)
        g_score = {start: 0}
        parents = {start: None}
        counter = itertools.count()
        h0 = h_func(start, end)
        self.priority_queue = [(h0, h0, next(counter), start)]
        visited[start] = True
        explored = 0
        found = False
        while self.priority_queue:
            _, _, _, node = heapq.heappop(self.priority_queue)
            if closed[node]:
                continue
            closed[node] = True
            explored += 1
            if node == end:
                found = True
                break
            for nb in passable_neighbors(maze, node):
                tentative = g_score[node] + 1
                if nb not in g_score or tentative < g_score[nb]:
                    g_score[nb] = tentative
                    parents[nb] = node
                    visited[nb] = True
                    h_nb = h_func(nb, end)
                    heapq.heappush(
                        self.priority_queue,
                        (tentative + h_nb, h_nb, next(counter), nb),
                    )
        elapsed = perf_counter() - began
        self.visited = visited
        path = reconstruct_path(parents, end) if found else []
        return make_search_result(path, explored, elapsed)
