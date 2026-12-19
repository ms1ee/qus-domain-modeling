"""A* pathfinding with a Manhattan distance heuristic."""

import heapq
import itertools
import time

from algorithms.common import (
    make_result,
    open_neighbors,
    prepare_search,
    reconstruct_path,
)


def manhattan_distance(node_a, node_b):
    """Return the Manhattan distance between two [row, column] nodes."""
    return abs(node_a[0] - node_b[0]) + abs(node_a[1] - node_b[1])


class AStarSolver:
    """Finds an optimal path using f = g + h with a priority queue.

    Attributes:
        heuristic: name of the heuristic in use ("manhattan").
        priority_queue: heap of (f, h, tie_breaker, node) tuples.
    """

    heuristic = "manhattan"

    def __init__(self):
        self.priority_queue = []

    def solve(self, maze_matrix, start_point, end_point):
        """Search for an optimal path. Returns a dict with found_solution,
        path, explored_nodes_count, path_length and search_time.

        Raises:
            ValueError / TypeError for invalid inputs.
        """
        open_mask, start, end = prepare_search(maze_matrix, start_point, end_point)
        began = time.perf_counter()

        counter = itertools.count()
        g_score = {start: 0}
        parents = {start: None}
        closed = set()
        h_start = manhattan_distance(start, end)
        self.priority_queue = [(h_start, h_start, next(counter), start)]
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
            g_node = g_score[node]
            for neighbour in open_neighbors(open_mask, node):
                if neighbour in closed:
                    continue
                tentative_g = g_node + 1
                if tentative_g < g_score.get(neighbour, float("inf")):
                    g_score[neighbour] = tentative_g
                    parents[neighbour] = node
                    h_value = manhattan_distance(neighbour, end)
                    heapq.heappush(
                        self.priority_queue,
                        (tentative_g + h_value, h_value, next(counter), neighbour),
                    )

        elapsed = time.perf_counter() - began
        path = reconstruct_path(parents, end) if found else []
        return make_result(found, path, explored, elapsed)
