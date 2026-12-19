"""A* pathfinding with a consistent heuristic (optimal paths)."""
import heapq
import itertools
import time

import numpy as np

from algorithms.common import (
    SearchResult,
    euclidean,
    manhattan,
    open_neighbors,
    prepare_search,
    reconstruct_path,
)
from config import ASTAR_HEURISTIC
from algorithms.common import MazeInputError


class AStarSolver:
    """Find an optimal path using A* search.

    The priority of a node is ``g + h`` where ``g`` is the true cost from
    the start and ``h`` is a heuristic (Manhattan by default, or Euclidean).
    Both heuristics are admissible and consistent on a 4-connected grid with
    unit step cost, so the returned path has the same length as BFS.
    """

    algorithm_name = "astar"
    HEURISTICS = {"manhattan": manhattan, "euclidean": euclidean}

    def __init__(self, heuristic=ASTAR_HEURISTIC):
        if heuristic not in self.HEURISTICS:
            raise MazeInputError(
                f"unsupported heuristic {heuristic!r}; choose from {sorted(self.HEURISTICS)}"
            )
        self.heuristic = heuristic
        self.visit_status = None
        self.priority_queue = []

    def solve(self, maze_matrix, start_point, end_point):
        """Search for an optimal path from start to end.

        Args:
            maze_matrix: 2-D 0/1 maze (1 = wall, 0 = passage).
            start_point: [row, col] start coordinate.
            end_point: [row, col] end coordinate.

        Returns:
            SearchResult: optimal path, nodes explored, search time, path length, found flag.
        """
        grid, start, end = prepare_search(maze_matrix, start_point, end_point)
        h_func = self.HEURISTICS[self.heuristic]
        began = time.perf_counter()

        closed = np.zeros(grid.shape, dtype=np.uint8)
        self.visit_status = closed
        counter = itertools.count()
        g_score = {start: 0}
        parent = {}
        h_start = h_func(start, end)
        heap = [(h_start, h_start, next(counter), start)]
        self.priority_queue = heap
        explored = 0
        found = False

        while heap:
            _, _, _, node = heapq.heappop(heap)
            if closed[node]:
                continue
            closed[node] = 1
            explored += 1
            if node == end:
                found = True
                break
            for neighbor in open_neighbors(grid, node):
                if closed[neighbor]:
                    continue
                tentative = g_score[node] + 1
                if tentative < g_score.get(neighbor, float("inf")):
                    g_score[neighbor] = tentative
                    parent[neighbor] = node
                    h_val = h_func(neighbor, end)
                    heapq.heappush(heap, (tentative + h_val, h_val, next(counter), neighbor))

        elapsed = time.perf_counter() - began
        path = reconstruct_path(parent, start, end) if found else []
        return SearchResult(
            path=path,
            nodes_explored=explored,
            search_time=elapsed,
            path_length=len(path),
            found=found,
        )
