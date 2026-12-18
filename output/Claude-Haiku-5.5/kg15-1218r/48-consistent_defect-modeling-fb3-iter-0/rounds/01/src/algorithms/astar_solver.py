"""A* pathfinding with a Manhattan distance heuristic."""

import heapq
import itertools
import time

import numpy as np

from algorithms.common import (
    build_search_result,
    check_search_inputs,
    open_neighbors,
    reconstruct_path,
)


class AStarSolver:
    """Finds an optimal path using f = g + h with a Manhattan heuristic.

    With unit step costs and a consistent heuristic, the path found has the
    same length as BFS while typically expanding fewer nodes.
    """

    algorithm_name = "astar"
    heuristic = "manhattan"

    def __init__(self):
        self.priority_queue = []
        self.g_score = None

    @staticmethod
    def manhattan_distance(a, b):
        """Return the Manhattan distance between two [row, col] points."""
        return abs(a[0] - b[0]) + abs(a[1] - b[1])

    def solve(self, maze_matrix, start_point, end_point):
        """Search for an optimal path from start_point to end_point.

        Returns:
            dict with found_solution, path (end -> start), path_length,
            explored_nodes_count, search_time, visit_order, error.
        """
        try:
            maze, start, end = check_search_inputs(maze_matrix, start_point, end_point)
        except (TypeError, ValueError) as exc:
            return build_search_result(False, [], 0, 0.0, [], error=str(exc))

        rows, cols = maze.shape
        grid = maze.tolist()
        self.g_score = np.full((rows, cols), np.inf, dtype=np.float64)
        closed = np.zeros((rows, cols), dtype=bool)
        parents = {}
        visit_order = []
        explored = 0
        found = False
        counter = itertools.count()

        began = time.perf_counter()
        self.g_score[start[0], start[1]] = 0.0
        h_start = self.manhattan_distance(start, end)
        self.priority_queue = [(h_start, h_start, next(counter), start)]
        heapq.heapify(self.priority_queue)

        while self.priority_queue:
            _, _, _, node = heapq.heappop(self.priority_queue)
            if closed[node[0], node[1]]:
                continue
            closed[node[0], node[1]] = True
            explored += 1
            visit_order.append([node[0], node[1]])
            if node == end:
                found = True
                break
            node_g = self.g_score[node[0], node[1]]
            for n_row, n_col in open_neighbors(grid, node[0], node[1]):
                if closed[n_row, n_col]:
                    continue
                tentative = node_g + 1.0
                if tentative < self.g_score[n_row, n_col]:
                    self.g_score[n_row, n_col] = tentative
                    parents[(n_row, n_col)] = node
                    h_value = self.manhattan_distance((n_row, n_col), end)
                    heapq.heappush(
                        self.priority_queue,
                        (tentative + h_value, h_value, next(counter), (n_row, n_col)),
                    )
        elapsed = time.perf_counter() - began

        path = reconstruct_path(parents, start, end) if found else []
        return build_search_result(found, path, explored, elapsed, visit_order)
