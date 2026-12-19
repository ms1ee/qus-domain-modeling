"""A* path solver with Manhattan or Euclidean heuristic."""

import heapq
import itertools
import math
from time import perf_counter
from typing import Any, Dict

import numpy as np

from algorithms.common import build_result, prepare_search, reconstruct_path
from maze_validator import Coord, open_neighbors


class AStarSolver:
    """Finds an optimal shortest path using A* with an admissible heuristic.

    Both supported heuristics never overestimate the remaining cost on a
    4-connected grid with unit step cost, so the returned path length equals
    the BFS optimum.
    """

    ALGORITHM_NAME = "astar"
    HEURISTICS = ("manhattan", "euclidean")

    def __init__(self, heuristic: str = "manhattan") -> None:
        if not isinstance(heuristic, str) or heuristic.lower() not in self.HEURISTICS:
            raise ValueError(
                f"unsupported heuristic {heuristic!r}; supported: {', '.join(self.HEURISTICS)}"
            )
        self.heuristic = heuristic.lower()
        self.visited_matrix: np.ndarray = np.zeros((0, 0), dtype=bool)
        self.priority_queue: list = []

    def _estimate(self, node: Coord, end: Coord) -> float:
        """Heuristic estimate of the remaining cost from node to end."""
        dr = abs(node[0] - end[0])
        dc = abs(node[1] - end[1])
        if self.heuristic == "manhattan":
            return float(dr + dc)
        return math.hypot(dr, dc)

    def solve(self, maze_matrix: Any, start_point: Any, end_point: Any) -> Dict[str, Any]:
        """Search for an optimal path from start_point to end_point."""
        try:
            maze, start, end = prepare_search(maze_matrix, start_point, end_point)
        except (TypeError, ValueError) as exc:
            return build_result(self.ALGORITHM_NAME, [], 0, 0.0, str(exc))

        begin = perf_counter()
        rows, cols = maze.shape
        self.visited_matrix = np.zeros((rows, cols), dtype=bool)
        self.priority_queue = []
        counter = itertools.count()
        best_g = {start: 0}
        parent = {start: None}
        heapq.heappush(self.priority_queue,
                       (self._estimate(start, end), 0, next(counter), start))
        explored = 0
        found = False

        while self.priority_queue:
            _, neg_g, _, current = heapq.heappop(self.priority_queue)
            g = -neg_g
            if self.visited_matrix[current]:
                continue
            if g > best_g.get(current, math.inf):
                continue  # stale queue entry
            self.visited_matrix[current] = True
            explored += 1
            if current == end:
                found = True
                break
            for neighbour in open_neighbors(maze, current):
                if self.visited_matrix[neighbour]:
                    continue
                new_g = g + 1
                if new_g < best_g.get(neighbour, math.inf):
                    best_g[neighbour] = new_g
                    parent[neighbour] = current
                    heapq.heappush(
                        self.priority_queue,
                        (new_g + self._estimate(neighbour, end), -new_g,
                         next(counter), neighbour),
                    )

        elapsed = perf_counter() - begin
        path = reconstruct_path(parent, end) if found else []
        return build_result(self.ALGORITHM_NAME, path, explored, elapsed)
