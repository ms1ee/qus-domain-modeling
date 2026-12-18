"""A* path solver with the Manhattan distance heuristic."""
from __future__ import annotations

import heapq
import time
from typing import Any, Dict, List, Optional, Tuple

from algorithms.grid_utils import (
    Coord,
    build_search_result,
    passable_neighbors,
    prepare_matrix,
    reconstruct_path,
    validate_endpoints,
)

HeapEntry = Tuple[int, int, int, Coord]


class AStarSolver:
    """Finds an optimal path using f = g + h with a priority queue."""

    algorithm_name = "astar"
    heuristic_function = "manhattan"

    def __init__(self) -> None:
        self.priority_queue: List[HeapEntry] = []

    @staticmethod
    def heuristic(a: Coord, b: Coord) -> int:
        """Manhattan distance, admissible and consistent on 4-connected grids."""
        return abs(a[0] - b[0]) + abs(a[1] - b[1])

    def solve(self, maze_matrix: Any, start_point: Any, end_point: Any) -> Dict[str, Any]:
        matrix = prepare_matrix(maze_matrix)
        start, end = validate_endpoints(matrix, start_point, end_point)
        began = time.perf_counter()
        g_score: Dict[Coord, int] = {start: 0}
        parent: Dict[Coord, Optional[Coord]] = {start: None}
        closed = set()
        expanded: List[Coord] = []
        counter = 0
        h0 = self.heuristic(start, end)
        self.priority_queue = [(h0, h0, counter, start)]
        found = False
        while self.priority_queue:
            _f, _h, _c, node = heapq.heappop(self.priority_queue)
            if node in closed:
                continue
            closed.add(node)
            expanded.append(node)
            if node == end:
                found = True
                break
            for nxt in passable_neighbors(matrix, node):
                if nxt in closed:
                    continue
                tentative = g_score[node] + 1
                if nxt not in g_score or tentative < g_score[nxt]:
                    g_score[nxt] = tentative
                    parent[nxt] = node
                    h = self.heuristic(nxt, end)
                    counter += 1
                    heapq.heappush(self.priority_queue, (tentative + h, h, counter, nxt))
        elapsed = time.perf_counter() - began
        path = reconstruct_path(parent, end) if found else []
        return build_search_result(found, path, len(expanded), elapsed, expanded)
