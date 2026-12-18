"""A* pathfinding with a Manhattan distance heuristic."""

import heapq
import itertools
import time

from algorithms.common import (OPEN, failure_result, iter_neighbors, make_result,
                               prepare_search, reconstruct_path)


def manhattan_distance(a, b):
    """Manhattan distance heuristic between two [row, col] coordinates."""
    return abs(a[0] - b[0]) + abs(a[1] - b[1])


class AStarSolver:
    """Find an optimal path with A* search.

    Attributes:
        priority_queue: heap of (f, h, tie_breaker, node) entries.
        g_scores: dict mapping node to the best known cost from the start.
    """

    name = "astar"
    heuristic = "manhattan"

    def __init__(self):
        self.priority_queue = []
        self.g_scores = {}

    def solve(self, maze_matrix, start_point, end_point):
        """Search for an optimal path.

        Returns:
            dict with found_solution, path, explored_nodes_count,
            search_time, path_length, error.
        """
        arr, start, end, err = prepare_search(maze_matrix, start_point, end_point)
        if err:
            return failure_result(err)

        t0 = time.perf_counter()
        counter = itertools.count()
        h_start = manhattan_distance(start, end)
        heap = [(h_start, h_start, next(counter), start)]
        self.priority_queue = heap
        g_scores = {start: 0}
        self.g_scores = g_scores
        parent = {start: None}
        closed = set()
        explored = 0
        found = False

        while heap:
            _, _, _, node = heapq.heappop(heap)
            if node in closed:
                continue
            closed.add(node)
            explored += 1
            if node == end:
                found = True
                break
            g_node = g_scores[node]
            for nb in iter_neighbors(node, arr.shape):
                if arr[nb] != OPEN or nb in closed:
                    continue
                tentative = g_node + 1
                if tentative < g_scores.get(nb, float("inf")):
                    g_scores[nb] = tentative
                    parent[nb] = node
                    h_nb = manhattan_distance(nb, end)
                    heapq.heappush(heap, (tentative + h_nb, h_nb, next(counter), nb))

        elapsed = time.perf_counter() - t0
        path = reconstruct_path(parent, end) if found else []
        return make_result(found, path, explored, elapsed)
