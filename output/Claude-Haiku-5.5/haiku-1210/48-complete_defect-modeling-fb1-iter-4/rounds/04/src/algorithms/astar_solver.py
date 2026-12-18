"""A* pathfinder using a Manhattan distance heuristic."""

import heapq
import itertools
import time

import numpy as np

from algorithms.common import build_result, neighbors, prepare_search_inputs, reconstruct_path


def manhattan_distance(a, b):
    """Return the Manhattan distance between two (row, column) nodes."""
    return abs(a[0] - b[0]) + abs(a[1] - b[1])


class AStarSolver:
    """Finds an optimal path using priority-queue heuristic search."""

    algorithm_name = "astar"

    def __init__(self):
        self.heuristic = "manhattan"

    def solve(self, maze_matrix, start_point, end_point):
        """Search for an optimal path from start_point to end_point.

        Returns:
            dict with found_solution, path, explored_nodes_count,
            path_length and search_time.
        """
        maze, start, end = prepare_search_inputs(maze_matrix, start_point, end_point)
        grid = maze.tolist()
        rows, cols = maze.shape
        began = time.perf_counter()

        counter = itertools.count()
        open_heap = [(manhattan_distance(start, end), 0, next(counter), start)]
        best_cost = {start: 0}
        parent = {start: None}
        closed = np.zeros((rows, cols), dtype=bool)
        explored = 0
        found = False

        while open_heap:
            _, _, _, node = heapq.heappop(open_heap)
            if closed[node]:
                continue
            closed[node] = True
            explored += 1
            if node == end:
                found = True
                break
            g_next = best_cost[node] + 1
            for nb in neighbors(grid, node):
                if closed[nb]:
                    continue
                if g_next < best_cost.get(nb, float("inf")):
                    best_cost[nb] = g_next
                    parent[nb] = node
                    h_value = manhattan_distance(nb, end)
                    heapq.heappush(open_heap, (g_next + h_value, h_value, next(counter), nb))

        elapsed = time.perf_counter() - began
        path = reconstruct_path(parent, end) if found else []
        return build_result(found, path, explored, elapsed)
