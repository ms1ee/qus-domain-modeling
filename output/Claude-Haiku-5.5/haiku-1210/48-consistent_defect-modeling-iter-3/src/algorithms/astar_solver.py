"""A* pathfinding with a binary-heap priority queue."""

from __future__ import annotations

import heapq
import itertools
import math
import time
from typing import Dict, List, Optional, Set, Tuple

from maze_utils import Coordinate, open_neighbors, prepare_search, reconstruct_path
from models import SearchResult

SUPPORTED_HEURISTICS = ("manhattan", "euclidean")


class AStarSolver:
    """Finds an optimal shortest path using f = g + h with an admissible heuristic."""

    name = "astar"

    def __init__(self, heuristic: str = "manhattan") -> None:
        if heuristic not in SUPPORTED_HEURISTICS:
            raise ValueError(
                f"unsupported heuristic {heuristic!r}; choose from {SUPPORTED_HEURISTICS}"
            )
        self.heuristic = heuristic
        self.priority_queue: List[Tuple] = []

    def _h(self, node: Coordinate, goal: Coordinate) -> float:
        d_row = abs(node[0] - goal[0])
        d_col = abs(node[1] - goal[1])
        if self.heuristic == "manhattan":
            return float(d_row + d_col)
        return math.hypot(d_row, d_col)

    def solve(self, maze_matrix, start_point, end_point) -> SearchResult:
        start, end, error = prepare_search(maze_matrix, start_point, end_point)
        if error is not None:
            return SearchResult.failure(error)

        began = time.perf_counter()
        counter = itertools.count()
        g_score: Dict[Coordinate, int] = {start: 0}
        parent: Dict[Coordinate, Coordinate] = {}
        closed: Set[Coordinate] = set()
        order: List[List[int]] = []
        h_start = self._h(start, end)
        self.priority_queue = [(h_start, h_start, next(counter), start)]
        peak = 1
        found = False

        while self.priority_queue:
            _, _, _, node = heapq.heappop(self.priority_queue)
            if node in closed:
                continue
            closed.add(node)
            order.append([node[0], node[1]])
            if node == end:
                found = True
                break
            g_node = g_score[node]
            for n_node in open_neighbors(maze_matrix, node):
                if n_node in closed:
                    continue
                tentative = g_node + 1
                if tentative < g_score.get(n_node, math.inf):
                    g_score[n_node] = tentative
                    parent[n_node] = node
                    h_val = self._h(n_node, end)
                    heapq.heappush(
                        self.priority_queue,
                        (tentative + h_val, h_val, next(counter), n_node),
                    )
            peak = max(peak, len(self.priority_queue) + len(closed))

        path_coords = reconstruct_path(parent, start, end) if found else []
        elapsed = time.perf_counter() - began
        return SearchResult(
            path=[[r, c] for r, c in path_coords],
            nodes_explored=len(closed),
            search_time=elapsed,
            path_length=max(len(path_coords) - 1, 0),
            found=found,
            visit_order=order,
            peak_memory_entries=peak,
        )
