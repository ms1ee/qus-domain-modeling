"""A* pathfinder with Manhattan or Euclidean heuristics."""

from __future__ import annotations

import heapq
import itertools
import math
from time import perf_counter
from typing import Dict, List, Set, Tuple

from algorithms.base import (
    Point,
    SearchResult,
    build_result,
    iter_open_neighbors,
    validate_search_inputs,
)


class AStarSolver:
    """Heuristic best-first search guaranteeing optimal paths.

    Both supported heuristics are admissible for unit-cost 4-connected grids,
    so the returned path length equals the BFS shortest path length.
    """

    name = "astar"
    HEURISTICS: Tuple[str, ...] = ("manhattan", "euclidean")

    def __init__(self, heuristic: str = "manhattan") -> None:
        if heuristic not in self.HEURISTICS:
            raise ValueError(f"unknown heuristic '{heuristic}'; choose from {self.HEURISTICS}")
        self.heuristic_name: str = heuristic
        self.priority_queue: List[tuple] = []

    def heuristic(self, node: Point, goal: Point) -> float:
        """Estimate remaining cost from node to goal."""
        d_row = abs(node[0] - goal[0])
        d_col = abs(node[1] - goal[1])
        if self.heuristic_name == "manhattan":
            return float(d_row + d_col)
        return math.hypot(d_row, d_col)

    def solve(self, maze_matrix, start_point, end_point) -> SearchResult:
        """Search for an optimal path from start_point to end_point."""
        arr, start, end, err = validate_search_inputs(maze_matrix, start_point, end_point)
        if err:
            return SearchResult(error=err)

        t0 = perf_counter()
        passable = (arr == 0).tolist()
        g_cost: Dict[Point, int] = {start: 0}
        parents: Dict[Point, Point] = {}
        closed: Set[Point] = set()
        order: List[List[int]] = []
        explored = 0
        found = False
        counter = itertools.count()

        h_start = self.heuristic(start, end)
        self.priority_queue = [(h_start, h_start, next(counter), start)]

        while self.priority_queue:
            _f, _h, _, node = heapq.heappop(self.priority_queue)
            if node in closed:
                continue
            closed.add(node)
            explored += 1
            order.append([node[0], node[1]])
            if node == end:
                found = True
                break
            for neighbour in iter_open_neighbors(passable, node):
                if neighbour in closed:
                    continue
                tentative = g_cost[node] + 1
                if tentative < g_cost.get(neighbour, math.inf):
                    g_cost[neighbour] = tentative
                    parents[neighbour] = node
                    h_val = self.heuristic(neighbour, end)
                    heapq.heappush(
                        self.priority_queue,
                        (tentative + h_val, h_val, next(counter), neighbour),
                    )

        return build_result(parents, start, end, explored, order, found, t0)
