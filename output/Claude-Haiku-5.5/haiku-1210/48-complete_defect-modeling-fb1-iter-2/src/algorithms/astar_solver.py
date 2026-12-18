"""A* pathfinder with admissible heuristics (optimal on unit-cost grids)."""

import heapq
import itertools
import math
import time

from algorithms.common import (
    make_result,
    open_neighbors,
    parse_search_inputs,
    reconstruct_path,
)


def manhattan_distance(a, b):
    """Manhattan distance between two (row, col) cells."""
    return abs(a[0] - b[0]) + abs(a[1] - b[1])


def euclidean_distance(a, b):
    """Euclidean distance between two (row, col) cells."""
    return math.hypot(a[0] - b[0], a[1] - b[1])


HEURISTICS = {
    "manhattan": manhattan_distance,
    "euclidean": euclidean_distance,
}


class AStarSolver:
    """Find an optimal path using A* with a binary-heap priority queue.

    Attributes:
        priority_queue: heap list used during the last search.
        heuristic: name of the heuristic in use ("manhattan" or "euclidean").
    """

    name = "astar"

    def __init__(self, heuristic="manhattan"):
        if heuristic not in HEURISTICS:
            raise ValueError(
                f"unsupported heuristic '{heuristic}'; choose from {sorted(HEURISTICS)}"
            )
        self.heuristic = heuristic
        self.priority_queue = []

    def solve(self, maze_matrix, start_point, end_point):
        """Search for an optimal path from start_point to end_point.

        Returns:
            dict with found_solution, path, explored_nodes_count,
            path_length and search_time.
        """
        matrix, start, end = parse_search_inputs(maze_matrix, start_point, end_point)
        h_func = HEURISTICS[self.heuristic]
        g_score = {start: 0}
        parent = {start: None}
        closed = set()
        counter = itertools.count()
        heap = [(h_func(start, end), h_func(start, end), next(counter), start)]
        self.priority_queue = heap
        explored = 0
        found = False

        began = time.perf_counter()
        while heap:
            _f, _h, _tie, node = heapq.heappop(heap)
            if node in closed:
                continue
            closed.add(node)
            explored += 1
            if node == end:
                found = True
                break
            for nb in open_neighbors(matrix, node):
                if nb in closed:
                    continue
                new_g = g_score[node] + 1
                if nb not in g_score or new_g < g_score[nb]:
                    g_score[nb] = new_g
                    parent[nb] = node
                    h_val = h_func(nb, end)
                    heapq.heappush(heap, (new_g + h_val, h_val, next(counter), nb))
        elapsed = time.perf_counter() - began

        path = reconstruct_path(parent, end) if found else []
        return make_result(found, path, explored, elapsed)
