"""A* pathfinding with an admissible heuristic."""

from __future__ import annotations

import heapq
import itertools
import math
import time

import numpy as np

from algorithms.grid_utils import (
    build_search_result,
    check_search_inputs,
    open_neighbors,
    reconstruct_path,
)

SUPPORTED_HEURISTICS = ("manhattan", "euclidean")


class AStarSolver:
    """Find an optimal path using A* with a Manhattan or Euclidean heuristic.

    Attributes:
        open_set: heap of (f_score, tie_breaker, cell) entries.
        g_score: float matrix of best known costs from the start.
        heuristic: name of the heuristic in use.
    """

    def __init__(self, heuristic="manhattan"):
        if heuristic not in SUPPORTED_HEURISTICS:
            raise ValueError(f"unsupported heuristic '{heuristic}'")
        self.heuristic = heuristic
        self.open_set = []
        self.g_score = None

    def _h(self, cell, goal):
        d_row = abs(cell[0] - goal[0])
        d_col = abs(cell[1] - goal[1])
        if self.heuristic == "manhattan":
            return float(d_row + d_col)
        return math.hypot(d_row, d_col)

    def solve(self, maze_matrix, start_point, end_point):
        """Search for an optimal path.

        Returns:
            dict with found_solution, path, explored_nodes_count, path_length,
            search_time.

        Raises:
            ValueError: when the inputs are invalid.
        """
        maze, start, end, errors = check_search_inputs(maze_matrix, start_point, end_point)
        if errors:
            raise ValueError("; ".join(errors))

        began = time.perf_counter()
        g = np.full(maze.shape, np.inf, dtype=np.float64)
        g[start] = 0.0
        self.g_score = g
        closed = np.zeros(maze.shape, dtype=bool)
        counter = itertools.count()
        self.open_set = [(self._h(start, end), next(counter), start)]
        parent = {}
        explored = 0
        found = False

        while self.open_set:
            _, _, current = heapq.heappop(self.open_set)
            if closed[current]:
                continue
            closed[current] = True
            explored += 1
            if current == end:
                found = True
                break
            for neighbour in open_neighbors(maze, *current):
                if closed[neighbour]:
                    continue
                tentative = g[current] + 1.0
                if tentative < g[neighbour]:
                    g[neighbour] = tentative
                    parent[neighbour] = current
                    heapq.heappush(
                        self.open_set,
                        (tentative + self._h(neighbour, end), next(counter), neighbour),
                    )

        elapsed = time.perf_counter() - began
        path = reconstruct_path(parent, start, end) if found else []
        return build_search_result(found, path, explored, elapsed)
