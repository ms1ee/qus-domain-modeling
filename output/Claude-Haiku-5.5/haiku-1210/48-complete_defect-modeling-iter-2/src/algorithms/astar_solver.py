"""A* path solver with a Manhattan distance heuristic."""

import heapq
import itertools
import time

import numpy as np

from algorithms.search_utils import (
    build_result,
    failure_result,
    iter_open_neighbors,
    prepare_search,
    reconstruct_path,
)


def manhattan_distance(a, b):
    """Manhattan distance between two (row, col) cells."""
    return abs(a[0] - b[0]) + abs(a[1] - b[1])


class AStarSolver:
    """Finds an optimal path using f = g + h with a consistent heuristic.

    Attributes:
        name: algorithm name.
        heuristic: name of the heuristic function used.
        visited: boolean matrix of expanded (closed) cells from the last solve.
    """

    def __init__(self):
        self.name = "A*"
        self.heuristic = "manhattan"
        self.visited = None

    def solve(self, maze_matrix, start_point, end_point):
        """Return a dict with found_solution, path, explored_nodes_count,
        path_length, search_time and error."""
        maze, start, end, error = prepare_search(maze_matrix, start_point, end_point)
        if error is not None:
            return failure_result(self.name, error)

        open_mask = (maze == 0).tolist()
        rows, cols = maze.shape
        closed = np.zeros((rows, cols), dtype=bool)
        g_score = {start: 0}
        parents = {start: None}
        counter = itertools.count()
        start_h = manhattan_distance(start, end)
        heap = [(start_h, start_h, next(counter), start)]
        explored = 0
        found = False

        began = time.perf_counter()
        while heap:
            _, _, _, current = heapq.heappop(heap)
            if closed[current]:
                continue
            closed[current] = True
            explored += 1
            if current == end:
                found = True
                break
            for neighbor in iter_open_neighbors(open_mask, current):
                tentative = g_score[current] + 1
                if tentative < g_score.get(neighbor, float("inf")):
                    g_score[neighbor] = tentative
                    parents[neighbor] = current
                    h_value = manhattan_distance(neighbor, end)
                    heapq.heappush(
                        heap,
                        (tentative + h_value, h_value, next(counter), neighbor),
                    )
        elapsed = time.perf_counter() - began

        self.visited = closed
        path = reconstruct_path(parents, end) if found else []
        return build_result(self.name, path, explored, elapsed)
