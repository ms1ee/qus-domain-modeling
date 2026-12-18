"""A* path finding with the Manhattan distance heuristic."""

from __future__ import annotations

import heapq
import itertools
import time
from typing import Any, Dict, List, Optional, Tuple

from algorithms.base import SearchResult, neighbors, prepare_search, reconstruct_path

Node = Tuple[int, int]


class AStarSolver:
    """Finds an optimal path using priority-queue guided search.

    Attributes:
        open_set: Binary heap of (f, h, tie-breaker, node) entries.
        heuristic_function: Name of the heuristic used.
    """

    def __init__(self) -> None:
        self.open_set: List[Tuple[int, int, int, Node]] = []
        self.heuristic_function: str = "manhattan"

    @staticmethod
    def heuristic(node: Node, goal: Node) -> int:
        """Manhattan distance, admissible for unit-cost 4-connected grids."""
        return abs(node[0] - goal[0]) + abs(node[1] - goal[1])

    def solve(self, maze_matrix: Any, start_point: Any, end_point: Any) -> SearchResult:
        """Search for an optimal path from start to end.

        Raises:
            ValueError: If the maze or the endpoints are invalid.
        """
        grid, start, end = prepare_search(maze_matrix, start_point, end_point)
        t0 = time.perf_counter()
        counter = itertools.count()
        g_cost: Dict[Node, int] = {start: 0}
        parents: Dict[Node, Optional[Node]] = {start: None}
        closed = set()
        h_start = self.heuristic(start, end)
        self.open_set = [(h_start, h_start, next(counter), start)]
        explored = 0
        found = False
        while self.open_set:
            _, _, _, node = heapq.heappop(self.open_set)
            if node in closed:
                continue
            closed.add(node)
            explored += 1
            if node == end:
                found = True
                break
            for nxt in neighbors(grid, node):
                if nxt in closed:
                    continue
                tentative = g_cost[node] + 1
                if tentative < g_cost.get(nxt, float("inf")):
                    g_cost[nxt] = tentative
                    parents[nxt] = node
                    h_val = self.heuristic(nxt, end)
                    heapq.heappush(self.open_set, (tentative + h_val, h_val, next(counter), nxt))
        elapsed = time.perf_counter() - t0
        path = reconstruct_path(parents, end) if found else []
        return SearchResult(
            path=path,
            nodes_explored=explored,
            search_time=elapsed,
            path_length=len(path),
            found=found,
            algorithm="astar",
        )
