"""A* pathfinder with admissible heuristics."""

from __future__ import annotations

import heapq
import itertools
import math
import time
from typing import Callable, Dict, List, Optional, Tuple

from algorithms.common import (
    Point,
    SearchResult,
    make_result,
    open_neighbors,
    prepare_search,
    reconstruct_path,
)


def manhattan_distance(a: Point, b: Point) -> float:
    """Manhattan distance heuristic."""
    return float(abs(a[0] - b[0]) + abs(a[1] - b[1]))


def euclidean_distance(a: Point, b: Point) -> float:
    """Euclidean distance heuristic."""
    return math.hypot(a[0] - b[0], a[1] - b[1])


HEURISTICS: Dict[str, Callable[[Point, Point], float]] = {
    "manhattan": manhattan_distance,
    "euclidean": euclidean_distance,
}


class AStarSolver:
    """Find an optimal path using A* search with a binary heap."""

    def __init__(self, heuristic: str = "manhattan") -> None:
        if heuristic not in HEURISTICS:
            raise ValueError(
                f"Unknown heuristic {heuristic!r}; choose from {sorted(HEURISTICS)}"
            )
        self.heuristic_name = heuristic
        self._heuristic = HEURISTICS[heuristic]
        self.priority_queue: List[Tuple[float, float, int, Point]] = []

    def solve(self, maze_matrix, start_point, end_point) -> SearchResult:
        """Search from start to end; the returned path runs from end to start."""
        start, end, error = prepare_search(maze_matrix, start_point, end_point)
        if error is not None:
            return SearchResult(error=error)

        t0 = time.perf_counter()
        counter = itertools.count()
        g_score: Dict[Point, int] = {start: 0}
        parents: Dict[Point, Optional[Point]] = {start: None}
        closed = set()
        self.priority_queue = []
        h_start = self._heuristic(start, end)
        heapq.heappush(self.priority_queue, (h_start, h_start, next(counter), start))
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
            for neighbour in open_neighbors(maze_matrix, node):
                if neighbour in closed:
                    continue
                tentative = g_node + 1
                if tentative < g_score.get(neighbour, math.inf):
                    g_score[neighbour] = tentative
                    parents[neighbour] = node
                    h_val = self._heuristic(neighbour, end)
                    heapq.heappush(
                        self.priority_queue,
                        (tentative + h_val, h_val, next(counter), neighbour),
                    )

        elapsed = time.perf_counter() - t0
        if not found:
            return SearchResult(
                nodes_explored=explored,
                search_time=elapsed,
                error="No path exists from start to end",
            )
        path = reconstruct_path(parents, end)
        return make_result(path, explored, elapsed)
