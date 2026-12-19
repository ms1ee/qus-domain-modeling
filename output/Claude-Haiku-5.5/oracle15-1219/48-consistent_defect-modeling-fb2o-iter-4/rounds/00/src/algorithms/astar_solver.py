"""A* pathfinding with a Manhattan-distance heuristic."""
from __future__ import annotations

import heapq
import itertools
import time
from typing import Dict, List, Optional, Set, Tuple

from algorithms.common import (
    Coord,
    SearchResult,
    open_neighbors,
    prepare_search,
    reconstruct_path,
)


def manhattan_distance(a: Coord, b: Coord) -> int:
    """Admissible and consistent heuristic for 4-connected unit-cost grids."""
    return abs(a[0] - b[0]) + abs(a[1] - b[1])


class AStarSolver:
    """Heuristic best-first search that returns an optimal-length path.

    Attributes
    ----------
    priority_queue : list
        Binary heap of ``(f, h, tie_breaker, node)`` entries.
    heuristic : str
        Name of the heuristic in use.
    """

    def __init__(self) -> None:
        self.priority_queue: List[Tuple[int, int, int, Coord]] = []
        self.heuristic: str = "manhattan"

    def solve(self, maze_matrix, start_point, end_point) -> SearchResult:
        """Search for an optimal path; the returned path runs from start to end."""
        try:
            _, open_mask, start, end = prepare_search(maze_matrix, start_point, end_point)
        except ValueError as exc:
            return SearchResult(error=str(exc))

        counter = itertools.count()
        g_score: Dict[Coord, int] = {start: 0}
        parent: Dict[Coord, Optional[Coord]] = {start: None}
        closed: Set[Coord] = set()
        h_start = manhattan_distance(start, end)
        self.priority_queue = [(h_start, h_start, next(counter), start)]
        visited_order: List[Coord] = []
        peak = 1
        found = False

        began = time.perf_counter()
        while self.priority_queue:
            _, _, _, node = heapq.heappop(self.priority_queue)
            if node in closed:
                continue
            closed.add(node)
            visited_order.append(node)
            if node == end:
                found = True
                break
            tentative = g_score[node] + 1
            for neighbor in open_neighbors(node, open_mask):
                if neighbor in closed:
                    continue
                if neighbor not in g_score or tentative < g_score[neighbor]:
                    g_score[neighbor] = tentative
                    parent[neighbor] = node
                    h_val = manhattan_distance(neighbor, end)
                    heapq.heappush(
                        self.priority_queue,
                        (tentative + h_val, h_val, next(counter), neighbor),
                    )
            peak = max(peak, len(self.priority_queue))
        elapsed = time.perf_counter() - began

        path = reconstruct_path(parent, end) if found else []
        return SearchResult(
            path=path,
            nodes_explored=len(visited_order),
            search_time=elapsed,
            path_length=len(path),
            found_solution=found,
            visited_order=visited_order,
            peak_frontier_size=peak,
        )
