"""A* pathfinding with admissible heuristics (finds optimal paths)."""

import heapq
import math
import time

from config import DEFAULT_HEURISTIC
from utils.grid_utils import (
    build_search_result,
    check_search_inputs,
    open_neighbors,
    reconstruct_path,
)


def manhattan_distance(a, b):
    """Manhattan (L1) distance between two (row, col) nodes."""
    return abs(a[0] - b[0]) + abs(a[1] - b[1])


def euclidean_distance(a, b):
    """Euclidean (L2) distance between two (row, col) nodes."""
    return math.hypot(a[0] - b[0], a[1] - b[1])


HEURISTICS = {
    "manhattan": manhattan_distance,
    "euclidean": euclidean_distance,
}


class AStarSolver:
    """Finds an optimal path using A* search.

    Attributes:
        heuristic_name: Name of the heuristic in use ("manhattan" or "euclidean").
        priority_queue: The open-set heap (populated during solve).
    """

    name = "astar"

    def __init__(self, heuristic=DEFAULT_HEURISTIC):
        if heuristic not in HEURISTICS:
            raise ValueError(
                f"unknown heuristic '{heuristic}'; choose from {sorted(HEURISTICS)}"
            )
        self.heuristic_name = heuristic
        self.priority_queue = []

    def solve(self, maze_matrix, start_point, end_point):
        """Search for an optimal path from start_point to end_point.

        Returns:
            dict: found_solution, path, explored_nodes_count, path_length,
                  search_time, error.
        """
        try:
            maze, start, end = check_search_inputs(maze_matrix, start_point, end_point)
        except (TypeError, ValueError) as exc:
            return build_search_result(False, [], 0, 0.0, str(exc))

        heuristic = HEURISTICS[self.heuristic_name]
        began = time.perf_counter()
        start_node = (start[0], start[1])
        target = (end[0], end[1])
        g_score = {start_node: 0}
        parent = {}
        closed = set()
        counter = 0
        self.priority_queue = [(heuristic(start_node, target), 0, counter, start_node)]
        explored = 0
        found = False
        while self.priority_queue:
            _, g, _, node = heapq.heappop(self.priority_queue)
            if node in closed:
                continue
            closed.add(node)
            explored += 1
            if node == target:
                found = True
                break
            for nb in open_neighbors(maze, node[0], node[1]):
                if nb in closed:
                    continue
                tentative = g + 1
                if tentative < g_score.get(nb, math.inf):
                    g_score[nb] = tentative
                    parent[nb] = node
                    counter += 1
                    f = tentative + heuristic(nb, target)
                    heapq.heappush(self.priority_queue, (f, tentative, counter, nb))
        elapsed = time.perf_counter() - began

        if not found:
            return build_search_result(False, [], explored, elapsed,
                                       "no path exists between start_point and end_point")
        path = reconstruct_path(parent, start, end)
        return build_search_result(True, path, explored, elapsed)
