"""A* pathfinding with a priority queue and admissible heuristics."""

import heapq
import math
import time

import numpy as np

from algorithms.grid_utils import DIRECTIONS
from algorithms.search_result import SearchResult


class AStarSolver:
    """Finds an optimal path using A* search.

    Attributes:
        priority_queue: binary heap of (f, -g, counter, cell) entries.
            Ties on f prefer larger g (nodes closer to the goal).
        heuristic: name of the heuristic ("manhattan" or "euclidean").
    """

    HEURISTICS = ("manhattan", "euclidean")

    def __init__(self, heuristic="manhattan"):
        if heuristic not in self.HEURISTICS:
            raise ValueError(
                f"unknown heuristic {heuristic!r}; choose from {self.HEURISTICS}"
            )
        self.heuristic = heuristic
        self.priority_queue = []
        self.closed = None

    def _estimate(self, cell, goal):
        d_row = abs(cell[0] - goal[0])
        d_col = abs(cell[1] - goal[1])
        if self.heuristic == "manhattan":
            return d_row + d_col
        return math.hypot(d_row, d_col)

    def search(self, maze, start, end):
        """Search from start to end.

        Returns:
            SearchResult; nodes_explored counts cells expanded (closed).
        """
        began = time.perf_counter()
        rows, cols = maze.shape
        grid = maze.tolist()
        self.closed = np.zeros((rows, cols), dtype=bool)
        g_score = {start: 0}
        parents = {start: None}
        counter = 0
        self.priority_queue = [(self._estimate(start, end), 0, counter, start)]
        explored = 0
        found = False

        while self.priority_queue:
            _, neg_g, _, cur = heapq.heappop(self.priority_queue)
            if self.closed[cur]:
                continue
            self.closed[cur] = True
            explored += 1
            if cur == end:
                found = True
                break
            g_cur = -neg_g
            row, col = cur
            for d_row, d_col in DIRECTIONS:
                n_row, n_col = row + d_row, col + d_col
                if (
                    0 <= n_row < rows
                    and 0 <= n_col < cols
                    and grid[n_row][n_col] == 0
                    and not self.closed[n_row, n_col]
                ):
                    nxt = (n_row, n_col)
                    tentative = g_cur + 1
                    if tentative < g_score.get(nxt, math.inf):
                        g_score[nxt] = tentative
                        parents[nxt] = cur
                        counter += 1
                        heapq.heappush(
                            self.priority_queue,
                            (
                                tentative + self._estimate(nxt, end),
                                -tentative,
                                counter,
                                nxt,
                            ),
                        )

        path = []
        if found:
            node = end
            while node is not None:
                path.append(node)
                node = parents[node]
            path.reverse()
        elapsed = time.perf_counter() - began
        return SearchResult(
            path=path,
            nodes_explored=explored,
            search_time=elapsed,
            path_length=len(path),
            found=found,
        )
