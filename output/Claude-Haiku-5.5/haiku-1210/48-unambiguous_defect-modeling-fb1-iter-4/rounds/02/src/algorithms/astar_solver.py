"""A* pathfinder with a Manhattan-distance heuristic."""

from __future__ import annotations

import heapq
import itertools
import math
import time

import numpy as np

from algorithms.common import (
    SearchResult,
    failure_result,
    open_neighbors,
    prepare_search,
    reconstruct_path,
)


class AStarSolver:
    """Finds an optimal path using a priority queue ordered by f = g + h.

    The Manhattan heuristic is admissible and consistent on 4-connected grids,
    so the returned path has the same length as BFS. Ties in f are broken in
    favour of the smaller h (nodes closer to the goal), which keeps the number
    of expanded nodes low.
    """

    algorithm_name = "astar"

    def __init__(self, heuristic_type: str = "manhattan") -> None:
        if heuristic_type != "manhattan":
            raise ValueError(f"Unsupported heuristic type: {heuristic_type}")
        self.heuristic_type = heuristic_type
        self.priority_queue: list = []
        self.visited: np.ndarray | None = None

    @staticmethod
    def heuristic(node: tuple[int, int], end: tuple[int, int]) -> int:
        """Manhattan distance between ``node`` and ``end``."""
        return abs(node[0] - end[0]) + abs(node[1] - end[1])

    def solve(self, maze_matrix, start_point, end_point) -> SearchResult:
        grid, start, end, errors = prepare_search(maze_matrix, start_point, end_point)
        if errors:
            return failure_result("; ".join(errors))

        started = time.perf_counter()
        counter = itertools.count()
        g_score = {start: 0}
        parent: dict = {}
        closed: set = set()
        visited = np.zeros(grid.shape, dtype=bool)
        visited[start] = True
        # Heap entries: (f, h, tie_counter, g, node)
        start_h = self.heuristic(start, end)
        self.priority_queue = [(start_h, start_h, next(counter), 0, start)]
        explored = 0
        found = False

        while self.priority_queue:
            _, _, _, g_value, node = heapq.heappop(self.priority_queue)
            if node in closed:
                continue
            closed.add(node)
            explored += 1
            if node == end:
                found = True
                break
            for neighbour in open_neighbors(grid, node):
                if neighbour in closed:
                    continue
                tentative = g_value + 1
                if tentative < g_score.get(neighbour, math.inf):
                    g_score[neighbour] = tentative
                    parent[neighbour] = node
                    visited[neighbour] = True
                    h_value = self.heuristic(neighbour, end)
                    heapq.heappush(
                        self.priority_queue,
                        (tentative + h_value, h_value, next(counter), tentative, neighbour),
                    )

        elapsed = time.perf_counter() - started
        self.visited = visited
        if not found:
            return failure_result("No path found from start to end", explored, elapsed)

        path = reconstruct_path(parent, start, end)
        return SearchResult(
            path=path,
            nodes_explored=explored,
            search_time=elapsed,
            path_length=len(path),
            found=True,
        )
