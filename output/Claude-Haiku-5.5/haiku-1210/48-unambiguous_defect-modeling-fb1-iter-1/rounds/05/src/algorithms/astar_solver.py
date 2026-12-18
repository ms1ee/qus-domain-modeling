"""A* pathfinder with Manhattan-distance heuristic."""

import heapq
import itertools
import os
import sys
import time

_SRC_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if _SRC_DIR not in sys.path:
    sys.path.insert(0, _SRC_DIR)

from config import PATH  # noqa: E402
from algorithms.common import (  # noqa: E402
    Coord,
    make_search_result,
    neighbors,
    prepare_search,
    reconstruct_path,
)


class AStarSolver:
    """Finds an optimal shortest path using A* search.

    The Manhattan distance is admissible and consistent for unit-cost
    4-connected grids, so the result has the same length as BFS while
    usually exploring far fewer nodes.
    """

    algorithm_name = "astar"
    heuristic = "manhattan"

    def __init__(self):
        self.memory = []

    @staticmethod
    def manhattan(a: Coord, b: Coord) -> int:
        """Manhattan distance heuristic."""
        return abs(a[0] - b[0]) + abs(a[1] - b[1])

    def solve(self, maze_matrix, start_point, end_point) -> dict:
        """Search for an optimal path from start_point to end_point.

        Returns:
            Dict with found_solution, path, explored_nodes_count,
            path_length and search_time.
        """
        maze, start, end = prepare_search(maze_matrix, start_point, end_point)
        rows, cols = maze.shape
        grid = maze.tolist()
        begin = time.perf_counter()

        g_score = {start: 0}
        parents = {start: None}
        closed = set()
        counter = itertools.count()
        h_start = self.manhattan(start, end)
        heap = [(h_start, h_start, next(counter), start)]
        self.memory = heap
        explored = 0
        found = False
        while heap:
            _, _, _, node = heapq.heappop(heap)
            if node in closed:
                continue
            closed.add(node)
            explored += 1
            if node == end:
                found = True
                break
            for nb in neighbors(node, rows, cols):
                if grid[nb[0]][nb[1]] != PATH or nb in closed:
                    continue
                tentative = g_score[node] + 1
                if nb not in g_score or tentative < g_score[nb]:
                    g_score[nb] = tentative
                    parents[nb] = node
                    h_value = self.manhattan(nb, end)
                    heapq.heappush(heap, (tentative + h_value, h_value, next(counter), nb))

        path = reconstruct_path(parents, end) if found else []
        elapsed = time.perf_counter() - begin
        return make_search_result(found, path, explored, elapsed)
