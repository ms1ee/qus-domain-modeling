"""A* pathfinding with Manhattan or Euclidean heuristics."""

import heapq
import itertools
import math
import time
from typing import Dict, List, Optional, Tuple

import numpy as np

from .common import (
    Point,
    SearchResult,
    open_grid,
    open_neighbors,
    prepare_search,
    reconstruct_path,
)

SUPPORTED_HEURISTICS = ("manhattan", "euclidean")


class AStarSolver:
    """Heuristic best-first search that returns an optimal path.

    Priority of a node is g (actual cost from start) + h (heuristic estimate
    of the remaining cost to the end). Both supported heuristics are
    admissible and consistent on unit-cost grids, so the path is optimal.
    """

    name = "astar"

    def __init__(self, heuristic: str = "manhattan") -> None:
        if heuristic not in SUPPORTED_HEURISTICS:
            raise ValueError(
                f"Unsupported heuristic '{heuristic}'. "
                f"Choose one of {', '.join(SUPPORTED_HEURISTICS)}."
            )
        self.heuristic = heuristic
        self.g_scores: Optional[np.ndarray] = None
        self.priority_queue: List[Tuple[float, int, Point]] = []

    def heuristic_value(self, point: Point, end: Point) -> float:
        """Estimate the remaining cost from ``point`` to ``end``."""
        d_row = abs(point[0] - end[0])
        d_col = abs(point[1] - end[1])
        if self.heuristic == "euclidean":
            return math.hypot(d_row, d_col)
        return float(d_row + d_col)

    def solve(self, maze_matrix, start_point, end_point) -> SearchResult:
        start, end = prepare_search(maze_matrix, start_point, end_point)
        grid = open_grid(maze_matrix)
        rows, cols = np.shape(maze_matrix)
        self.g_scores = np.full((rows, cols), np.inf, dtype=float)
        self.g_scores[start] = 0.0
        closed = np.zeros((rows, cols), dtype=bool)
        counter = itertools.count()
        self.priority_queue = [(self.heuristic_value(start, end), next(counter), start)]
        parent: Dict[Point, Point] = {}
        explored = 0
        found = False

        began = time.perf_counter()
        while self.priority_queue:
            _, _, current = heapq.heappop(self.priority_queue)
            if closed[current]:
                continue
            closed[current] = True
            explored += 1
            if current == end:
                found = True
                break
            g_current = float(self.g_scores[current])
            for neighbor in open_neighbors(grid, current):
                if closed[neighbor]:
                    continue
                tentative = g_current + 1.0
                if tentative < self.g_scores[neighbor]:
                    self.g_scores[neighbor] = tentative
                    parent[neighbor] = current
                    priority = tentative + self.heuristic_value(neighbor, end)
                    heapq.heappush(self.priority_queue, (priority, next(counter), neighbor))
        elapsed = time.perf_counter() - began

        path = reconstruct_path(parent, start, end) if found else []
        return SearchResult(
            path=path,
            nodes_explored=explored,
            search_time=elapsed,
            path_length=len(path),
            found=found,
        )
