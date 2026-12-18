"""A* pathfinding with a Manhattan distance heuristic."""

import heapq
import itertools
import time

from algorithms.common import build_path, make_result, neighbors, prepare_search


def manhattan(a, b):
    """Manhattan distance between two (row, col) nodes."""
    return abs(a[0] - b[0]) + abs(a[1] - b[1])


class AStarSolver:
    """Finds an optimal path using a priority queue ordered by f = g + h."""

    algorithm_name = "astar"
    heuristic = "manhattan"

    def solve(self, maze_matrix, start_point, end_point):
        """Return a dict with found_solution, path (start to end),
        explored_nodes_count, path_length and search_time."""
        open_mask, start, end = prepare_search(maze_matrix, start_point, end_point)
        t0 = time.perf_counter()
        counter = itertools.count()
        h0 = manhattan(start, end)
        heap = [(h0, h0, next(counter), 0, start)]
        g_best = {start: 0}
        parents = {start: None}
        closed = set()
        explored = 0
        found = False
        while heap:
            _, _, _, g, node = heapq.heappop(heap)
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
                ng = g + 1
                if ng < g_best.get(nb, float("inf")):
                    g_best[nb] = ng
                    parents[nb] = node
                    hn = manhattan(nb, end)
                    heapq.heappush(heap, (ng + hn, hn, next(counter), ng, nb))
        elapsed = time.perf_counter() - t0
        path = build_path(parents, end) if found else []
        return make_result(found, path, explored, elapsed)
