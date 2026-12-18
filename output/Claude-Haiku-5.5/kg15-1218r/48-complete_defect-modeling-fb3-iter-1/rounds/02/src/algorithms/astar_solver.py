"""A* pathfinding with admissible heuristics."""

from __future__ import annotations

import heapq
import itertools
import math
import time
from typing import Dict, List, Tuple

from algorithms.common import (
    SearchResult,
    open_neighbors,
    reconstruct_path,
    to_path_list,
)


class AStarSolver:
    """Finds an optimal shortest path using f = g + h with a priority queue.

    Supported heuristics ('manhattan' and 'euclidean') are both admissible for
    4-connected grids, so the returned path is always optimal.

    Attributes:
        heuristic_name: name of the heuristic in use.
        priority_queue: heap of the last search (entries: (f, h, id, cell)).
    """

    algorithm_name = "astar"
    HEURISTICS = ("manhattan", "euclidean")

    def __init__(self, heuristic: str = "manhattan") -> None:
        if heuristic not in self.HEURISTICS:
            raise ValueError(
                f"Unknown heuristic {heuristic!r}; choose from {self.HEURISTICS}"
            )
        self.heuristic_name: str = heuristic
        self.priority_queue: List[Tuple[float, float, int, Tuple[int, int]]] = []

    def heuristic(self, cell: Tuple[int, int], goal: Tuple[int, int]) -> float:
        """Estimate the remaining cost from cell to goal."""
        d_row = abs(cell[0] - goal[0])
        d_col = abs(cell[1] - goal[1])
        if self.heuristic_name == "manhattan":
            return float(d_row + d_col)
        return math.hypot(d_row, d_col)

    def search(
        self,
        maze,
        start: Tuple[int, int],
        end: Tuple[int, int],
    ) -> SearchResult:
        """Search for an optimal path from start to end in a validated maze."""
        begin = time.perf_counter()
        counter = itertools.count()
        g_score: Dict[Tuple[int, int], int] = {start: 0}
        parent: Dict[Tuple[int, int], Tuple[int, int]] = {}
        closed = set()

        h_start = self.heuristic(start, end)
        heap: List[Tuple[float, float, int, Tuple[int, int]]] = [
            (h_start, h_start, next(counter), start)
        ]
        self.priority_queue = heap

        explored = 0
        found = False
        while heap:
            _, _, _, current = heapq.heappop(heap)
            if current in closed:
                continue
            closed.add(current)
            explored += 1
            if current == end:
                found = True
                break
            for neighbour in open_neighbors(maze, current):
                if neighbour in closed:
                    continue
                tentative_g = g_score[current] + 1
                if tentative_g < g_score.get(neighbour, math.inf):
                    g_score[neighbour] = tentative_g
                    parent[neighbour] = current
                    h_value = self.heuristic(neighbour, end)
                    heapq.heappush(
                        heap,
                        (tentative_g + h_value, h_value, next(counter), neighbour),
                    )

        elapsed = time.perf_counter() - begin
        if not found:
            return SearchResult(path=[], nodes_explored=explored, search_time=elapsed,
                                path_length=0, found=False)
        path = reconstruct_path(parent, start, end)
        return SearchResult(
            path=to_path_list(path),
            nodes_explored=explored,
            search_time=elapsed,
            path_length=len(path),
            found=True,
        )
