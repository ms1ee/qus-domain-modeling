"""A* pathfinding with a Manhattan-distance heuristic.

The heuristic is admissible and consistent on unit-cost grids, so the first
time the goal is removed from the priority queue the path is optimal.
"""

import heapq
import itertools
import time

from utils.grid import (make_search_result, open_neighbors, prepare_solver_inputs,
                        reconstruct_path)


def manhattan_distance(a, b):
    """Return the Manhattan distance between two (row, col) nodes."""
    return abs(a[0] - b[0]) + abs(a[1] - b[1])


class AStarSolver:
    """Finds an optimal path using A* search."""

    heuristic_name = "manhattan"

    def __init__(self):
        self.priority_queue = []

    def heuristic(self, node, goal):
        """Heuristic estimate of the remaining cost from node to goal."""
        return manhattan_distance(node, goal)

    def solve(self, maze_matrix, start_point, end_point):
        """Search for an optimal path from start_point to end_point.

        Returns:
            dict with found_solution, path, explored_nodes_count, path_length,
            search_time and error.
        """
        arr, start, end, error = prepare_solver_inputs(maze_matrix, start_point, end_point)
        if error:
            return make_search_result(False, [], 0, 0.0, error=error)

        began = time.perf_counter()
        counter = itertools.count()
        g_score = {start: 0}
        parent = {start: None}
        closed = set()
        self.priority_queue = [(self.heuristic(start, end), 0, next(counter), start)]
        explored = 0
        found = False
        while self.priority_queue:
            _, _, _, node = heapq.heappop(self.priority_queue)
            if node in closed:
                continue
            closed.add(node)
            explored += 1
            if node == end:
                found = True
                break
            tentative = g_score[node] + 1
            for neighbor in open_neighbors(arr, node):
                if neighbor in closed:
                    continue
                if tentative < g_score.get(neighbor, float("inf")):
                    g_score[neighbor] = tentative
                    parent[neighbor] = node
                    h_value = self.heuristic(neighbor, end)
                    heapq.heappush(
                        self.priority_queue,
                        (tentative + h_value, h_value, next(counter), neighbor),
                    )
        elapsed = time.perf_counter() - began

        path = reconstruct_path(parent, end) if found else []
        return make_search_result(found, path, explored, elapsed)
