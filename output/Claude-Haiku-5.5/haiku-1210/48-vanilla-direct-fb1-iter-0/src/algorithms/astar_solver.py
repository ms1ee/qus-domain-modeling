"""A* pathfinder with a Manhattan-distance heuristic."""

import heapq
import itertools
import time
from typing import Any, Dict

from algorithms.search_common import make_search_result, prepare_search
from utils.grid import open_neighbors, reconstruct_path


def manhattan(a, b) -> int:
    """Manhattan distance heuristic (admissible and consistent on 4-connected grids)."""
    return abs(a[0] - b[0]) + abs(a[1] - b[1])


class AStarSolver:
    """Best-first search with f = g + h; returns an optimal shortest path."""

    name = "astar"

    def solve(self, maze_matrix: Any, start_point: Any, end_point: Any) -> Dict[str, Any]:
        start, end = prepare_search(maze_matrix, start_point, end_point)
        t0 = time.perf_counter()
        counter = itertools.count()
        h_start = manhattan(start, end)
        heap = [(h_start, h_start, 0, next(counter), start)]
        g_score = {start: 0}
        parent = {start: None}
        closed = set()
        explored = 0
        found = False
        while heap:
            _f, _h, g_cost, _, node = heapq.heappop(heap)
            if node in closed:
                continue
            closed.add(node)
            explored += 1
            if node == end:
                found = True
                break
            for nb in open_neighbors(maze_matrix, node[0], node[1]):
                if nb in closed:
                    continue
                tentative = g_cost + 1
                if tentative < g_score.get(nb, float("inf")):
                    g_score[nb] = tentative
                    parent[nb] = node
                    h_val = manhattan(nb, end)
                    heapq.heappush(heap, (tentative + h_val, h_val, tentative, next(counter), nb))
        elapsed = time.perf_counter() - t0
        path = reconstruct_path(parent, end) if found else []
        return make_search_result(path, explored, elapsed)
