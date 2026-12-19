"""A* pathfinding with Manhattan or Euclidean heuristics."""

from __future__ import annotations

import heapq
import itertools
import math
import time

import numpy as np

from algorithms.common import (
    SearchResult,
    check_endpoints,
    ensure_maze,
    iter_neighbors,
    parse_point,
    reconstruct_path,
    to_coord_list,
)


class AStarSolver:
    """Heuristic best-first search guaranteeing an optimal path.

    Attributes:
        heuristic: "manhattan" (default) or "euclidean".
        g_score: numpy float matrix of best known costs from the last search.
    """

    name = "astar"
    HEURISTICS = ("manhattan", "euclidean")

    def __init__(self, heuristic="manhattan"):
        if heuristic not in self.HEURISTICS:
            raise ValueError(f"heuristic must be one of {self.HEURISTICS}, got {heuristic!r}")
        self.heuristic = heuristic
        self.g_score = None

    def _h(self, cell, goal):
        d_row = abs(cell[0] - goal[0])
        d_col = abs(cell[1] - goal[1])
        if self.heuristic == "manhattan":
            return float(d_row + d_col)
        return math.hypot(d_row, d_col)

    def solve(self, maze_matrix, start_point, end_point) -> SearchResult:
        maze = ensure_maze(maze_matrix)
        start = parse_point(start_point, maze.shape, "start_point")
        end = parse_point(end_point, maze.shape, "end_point")
        check_endpoints(maze, start, end)

        began = time.perf_counter()
        g = np.full(maze.shape, np.inf, dtype=float)
        g[start] = 0.0
        self.g_score = g
        closed = np.zeros(maze.shape, dtype=bool)
        parent = {start: None}
        counter = itertools.count()
        h0 = self._h(start, end)
        heap = [(h0, h0, next(counter), start)]
        visit_order = []
        explored = 0
        found = False

        while heap:
            _, _, _, node = heapq.heappop(heap)
            if closed[node]:
                continue
            closed[node] = True
            explored += 1
            visit_order.append(node)
            if node == end:
                found = True
                break
            for nxt in iter_neighbors(maze, node):
                if closed[nxt]:
                    continue
                tentative = float(g[node]) + 1.0
                if tentative < g[nxt]:
                    g[nxt] = tentative
                    parent[nxt] = node
                    h_next = self._h(nxt, end)
                    heapq.heappush(heap, (tentative + h_next, h_next, next(counter), nxt))

        elapsed = time.perf_counter() - began
        if not found:
            return SearchResult(
                path=[],
                nodes_explored=explored,
                search_time=elapsed,
                path_length=0,
                found=False,
                visited_order=to_coord_list(visit_order),
            )
        path = reconstruct_path(parent, end)
        return SearchResult(
            path=to_coord_list(path),
            nodes_explored=explored,
            search_time=elapsed,
            path_length=len(path),
            found=True,
            visited_order=to_coord_list(visit_order),
        )
