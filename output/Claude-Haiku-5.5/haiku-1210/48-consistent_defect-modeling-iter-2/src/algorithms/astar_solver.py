"""A* pathfinder using the Manhattan distance heuristic."""
import heapq
import itertools
import time

import numpy as np

from algorithms.grid_utils import (
    build_search_result,
    iter_neighbors,
    prepare_search,
    reconstruct_path,
)


def manhattan_distance(a, b):
    """Manhattan distance between two [row, col] coordinates."""
    return abs(a[0] - b[0]) + abs(a[1] - b[1])


class AStarSolver:
    """Finds an optimal shortest path using A* with a consistent heuristic.

    Attributes:
        heuristic: name of the heuristic in use ("manhattan").
        priority_queue: the open-set min-heap of (f, h, counter, node).
        visited_matrix: boolean matrix of expanded (closed) nodes.
    """

    def __init__(self):
        self.heuristic = "manhattan"
        self.priority_queue = []
        self.visited_matrix = None

    def solve(self, maze_matrix, start_point, end_point):
        """Search for an optimal path from start_point to end_point.

        Returns:
            dict with found_solution, path (start to end), explored_nodes_count
            (nodes expanded), path_length, search_time and visit_order.
        """
        passable, start, end = prepare_search(maze_matrix, start_point, end_point)
        began = time.perf_counter()
        shape = passable.shape
        closed = np.zeros(shape, dtype=bool)
        self.visited_matrix = closed

        counter = itertools.count()
        g_score = {start: 0}
        parent = {start: None}
        h_start = manhattan_distance(start, end)
        self.priority_queue = [(h_start, h_start, next(counter), start)]
        visit_order = []
        explored = 0
        found = False

        while self.priority_queue:
            _, _, _, current = heapq.heappop(self.priority_queue)
            if closed[current]:
                continue
            closed[current] = True
            explored += 1
            visit_order.append(current)
            if current == end:
                found = True
                break
            g_current = g_score[current]
            for nxt in iter_neighbors(current, shape):
                if not bool(passable[nxt]) or closed[nxt]:
                    continue
                tentative = g_current + 1
                if nxt not in g_score or tentative < g_score[nxt]:
                    g_score[nxt] = tentative
                    parent[nxt] = current
                    h_next = manhattan_distance(nxt, end)
                    heapq.heappush(
                        self.priority_queue,
                        (tentative + h_next, h_next, next(counter), nxt),
                    )

        elapsed = time.perf_counter() - began
        path = reconstruct_path(parent, end) if found else []
        return build_search_result(found, path, explored, elapsed, visit_order)
