"""A* pathfinding with Manhattan distance heuristic."""

import heapq
import itertools
import time

import numpy as np

from algorithms.search_utils import (
    make_result,
    open_neighbors,
    prepare_search,
    reconstruct_path,
)


def manhattan_distance(a, b):
    """Manhattan distance heuristic between two [row, column] nodes."""
    return abs(a[0] - b[0]) + abs(a[1] - b[1])


class AStarSolver:
    """Heuristic best-first search returning an optimal path for unit costs."""

    ALGORITHM_NAME = "astar"

    def __init__(self):
        self.priority_queue = []
        self.g_scores = None

    def solve(self, maze_matrix, start_point, end_point):
        """Search for an optimal path. Returns a standard result dictionary."""
        began = time.perf_counter()
        try:
            grid, start, end = prepare_search(maze_matrix, start_point, end_point)
        except (TypeError, ValueError) as exc:
            return make_result(self.ALGORITHM_NAME, False, [], 0,
                               time.perf_counter() - began, str(exc))

        walkable = grid == 0
        self.g_scores = np.full(grid.shape, np.inf, dtype=float)
        self.g_scores[start] = 0.0
        closed = np.zeros(grid.shape, dtype=bool)
        parents = {start: None}
        counter = itertools.count()
        start_h = manhattan_distance(start, end)
        self.priority_queue = [(start_h, start_h, next(counter), start)]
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
            for neighbor in open_neighbors(walkable, node):
                tentative = self.g_scores[node] + 1.0
                if tentative < self.g_scores[neighbor]:
                    self.g_scores[neighbor] = tentative
                    parents[neighbor] = node
                    h_value = manhattan_distance(neighbor, end)
                    heapq.heappush(
                        self.priority_queue,
                        (tentative + h_value, h_value, next(counter), neighbor),
                    )

        path = reconstruct_path(parents, end) if found else []
        return make_result(self.ALGORITHM_NAME, found, path, explored,
                           time.perf_counter() - began)
