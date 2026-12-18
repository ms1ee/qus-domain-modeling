"""A* pathfinding with the Manhattan distance heuristic."""

import heapq
import itertools
import time

from algorithms.common import (
    failure_result,
    iter_neighbors,
    make_result,
    prepare_search,
    reconstruct_path,
)


class AStarSolver:
    """Finds an optimal shortest path guided by a consistent heuristic."""

    algorithm_name = "astar"
    heuristic_name = "manhattan"

    def __init__(self):
        self.priority_queue = []

    @staticmethod
    def heuristic(node, goal):
        """Manhattan distance between two [row, column] coordinates."""
        return abs(node[0] - goal[0]) + abs(node[1] - goal[1])

    def solve(self, maze_matrix, start_point, end_point):
        """Search for an optimal path from start_point to end_point."""
        open_mask, start, end, error = prepare_search(maze_matrix, start_point, end_point)
        if error is not None:
            return failure_result(self.algorithm_name, error)

        began = time.perf_counter()
        counter = itertools.count()
        g_score = {start: 0}
        parent = {start: None}
        closed = set()
        explored = 0
        found = False
        self.priority_queue = [(self.heuristic(start, end), next(counter), start)]

        while self.priority_queue:
            _, _, node = heapq.heappop(self.priority_queue)
            if node in closed:
                continue
            closed.add(node)
            explored += 1
            if node == end:
                found = True
                break
            g_node = g_score[node]
            for neighbor in iter_neighbors(open_mask, node):
                if neighbor in closed:
                    continue
                tentative = g_node + 1
                if tentative < g_score.get(neighbor, float("inf")):
                    g_score[neighbor] = tentative
                    parent[neighbor] = node
                    f_value = tentative + self.heuristic(neighbor, end)
                    heapq.heappush(
                        self.priority_queue, (f_value, next(counter), neighbor)
                    )

        elapsed = time.perf_counter() - began
        path = reconstruct_path(parent, end) if found else []
        return make_result(self.algorithm_name, found, path, explored, elapsed)
