"""A* path finding with a binary-heap priority queue and admissible heuristics."""

import heapq
import itertools
import math
import time

from grid_utils import (
    build_result,
    error_result,
    neighbors,
    prepare_search,
    reconstruct_path,
)


def manhattan_distance(a, b):
    """Manhattan (L1) distance between two grid nodes."""
    return abs(a[0] - b[0]) + abs(a[1] - b[1])


def euclidean_distance(a, b):
    """Euclidean (L2) distance between two grid nodes."""
    return math.hypot(a[0] - b[0], a[1] - b[1])


HEURISTICS = {
    "manhattan": manhattan_distance,
    "euclidean": euclidean_distance,
}


class AStarSolver:
    """Finds an optimal path using f = g + h with a priority queue.

    priority_queue: heap of (f, h, tie_breaker, g, node) entries
    heuristic_name: name of the heuristic in use ("manhattan" or "euclidean")
    """

    algorithm_name = "astar"

    def __init__(self, heuristic_name="manhattan"):
        if heuristic_name not in HEURISTICS:
            raise ValueError(
                f"unknown heuristic {heuristic_name!r}; choose from {', '.join(HEURISTICS)}"
            )
        self.heuristic_name = heuristic_name
        self.heuristic = HEURISTICS[heuristic_name]
        self.priority_queue = []

    def solve(self, maze_matrix, start_point, end_point):
        """Return a dict with found_solution, path, explored_nodes_count,
        path_length, search_time (and error when inputs are invalid)."""
        t0 = time.perf_counter()
        try:
            open_mask, start, end = prepare_search(maze_matrix, start_point, end_point)
        except ValueError as exc:
            return error_result(str(exc))

        counter = itertools.count()
        h_start = self.heuristic(start, end)
        self.priority_queue = [(h_start, h_start, next(counter), 0, start)]
        best_g = {start: 0}
        parents = {start: None}
        closed = set()
        explored = 0
        found = False

        while self.priority_queue:
            _, _, _, g_cost, node = heapq.heappop(self.priority_queue)
            if node in closed:
                continue
            closed.add(node)
            explored += 1
            if node == end:
                found = True
                break
            for nb in neighbors(open_mask, node):
                if nb in closed:
                    continue
                new_g = g_cost + 1
                if nb not in best_g or new_g < best_g[nb]:
                    best_g[nb] = new_g
                    parents[nb] = node
                    h_val = self.heuristic(nb, end)
                    heapq.heappush(
                        self.priority_queue,
                        (new_g + h_val, h_val, next(counter), new_g, nb),
                    )

        path = reconstruct_path(parents, end) if found else []
        return build_result(path, explored, t0)
