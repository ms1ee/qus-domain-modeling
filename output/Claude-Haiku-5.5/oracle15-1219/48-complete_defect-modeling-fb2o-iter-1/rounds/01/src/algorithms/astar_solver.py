"""A* pathfinding with Manhattan or Euclidean heuristics."""

import heapq
import itertools
import math
import time

import numpy as np

from algorithms.search_common import (
    build_search_result,
    get_open_neighbors,
    prepare_search,
    reconstruct_path,
)
from config import ASTAR_HEURISTIC, SUPPORTED_HEURISTICS


class AStarSolver:
    """Heuristic best-first search guaranteeing an optimal path.

    Attributes:
        priority_queue: heap of (f_score, tie_breaker, node) entries.
        heuristic: name of the heuristic in use ("manhattan" or "euclidean").
        visited: boolean matrix of closed (expanded) nodes.
    """

    algorithm_name = "astar"

    def __init__(self, heuristic=ASTAR_HEURISTIC):
        if heuristic not in SUPPORTED_HEURISTICS:
            raise ValueError(
                f"Unsupported heuristic {heuristic!r}; choose from {SUPPORTED_HEURISTICS}"
            )
        self.heuristic = heuristic
        self.priority_queue = []
        self.visited = None

    def heuristic_value(self, node, goal):
        """Estimate the remaining cost from node to goal (admissible for unit steps)."""
        d_row = abs(node[0] - goal[0])
        d_col = abs(node[1] - goal[1])
        if self.heuristic == "euclidean":
            return math.hypot(d_row, d_col)
        return float(d_row + d_col)

    def solve(self, maze_matrix, start_point, end_point):
        """Search for an optimal path; returns path, explored count, time and length."""
        maze, start, end = prepare_search(maze_matrix, start_point, end_point)
        began = time.perf_counter()

        self.visited = np.zeros(maze.shape, dtype=bool)
        counter = itertools.count()
        g_score = {start: 0}
        parents = {start: None}
        closed = set()
        self.priority_queue = [(self.heuristic_value(start, end), next(counter), start)]
        heapq.heapify(self.priority_queue)
        explored = 0
        found = False

        while self.priority_queue:
            _f, _tie, node = heapq.heappop(self.priority_queue)
            if node in closed:
                continue
            closed.add(node)
            self.visited[node] = True
            explored += 1
            if node == end:
                found = True
                break
            tentative = g_score[node] + 1
            for neighbor in get_open_neighbors(maze, node):
                if neighbor in closed:
                    continue
                if neighbor not in g_score or tentative < g_score[neighbor]:
                    g_score[neighbor] = tentative
                    parents[neighbor] = node
                    f_score = tentative + self.heuristic_value(neighbor, end)
                    heapq.heappush(
                        self.priority_queue, (f_score, next(counter), neighbor)
                    )

        path = reconstruct_path(parents, end) if found else []
        elapsed = time.perf_counter() - began
        return build_search_result(path, explored, elapsed)
