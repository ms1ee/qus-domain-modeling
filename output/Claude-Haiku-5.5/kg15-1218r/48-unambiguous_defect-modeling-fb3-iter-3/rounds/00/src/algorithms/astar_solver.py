"""A* pathfinding with a Manhattan-distance heuristic."""

import heapq
import itertools
import time

import numpy as np

from .common import (
    NEIGHBOR_OFFSETS,
    PATH_VALUE,
    SearchResult,
    make_search_result,
    prepare_search,
)


class AStarSolver:
    """Find an optimal shortest path using A* with an admissible heuristic.

    The Manhattan distance is admissible and consistent for 4-neighbour grids
    with unit step costs, so the returned path length equals the BFS result.

    Attributes:
        visit_status: uint8 matrix marking expanded (closed) cells.
        priority_queue: heap of tuples ``(f, g, tie_breaker, node)``.
        heuristic: name of the heuristic in use.
    """

    def __init__(self):
        self.visit_status = None
        self.priority_queue = []
        self.heuristic = "manhattan"

    @staticmethod
    def manhattan(a, b) -> int:
        """Manhattan distance between two ``(row, col)`` coordinates."""
        return abs(a[0] - b[0]) + abs(a[1] - b[1])

    def solve(self, maze_matrix, start_point, end_point) -> SearchResult:
        """Search from start to end and return a SearchResult."""
        maze, start, end = prepare_search(maze_matrix, start_point, end_point)
        grid = maze.tolist()
        rows, cols = maze.shape
        self.visit_status = np.zeros((rows, cols), dtype=np.uint8)
        counter = itertools.count()
        self.priority_queue = [(self.manhattan(start, end), 0, next(counter), start)]
        g_score = {start: 0}
        parents = {start: None}
        closed = set()
        explored = 0
        found = False

        t0 = time.perf_counter()
        while self.priority_queue:
            _, g, _, node = heapq.heappop(self.priority_queue)
            if node in closed:
                continue
            closed.add(node)
            self.visit_status[node[0], node[1]] = 1
            explored += 1
            if node == end:
                found = True
                break
            r, c = node
            for dr, dc in NEIGHBOR_OFFSETS:
                nr, nc = r + dr, c + dc
                if not (0 <= nr < rows and 0 <= nc < cols):
                    continue
                if grid[nr][nc] != PATH_VALUE:
                    continue
                nb = (nr, nc)
                if nb in closed:
                    continue
                new_g = g + 1
                if new_g < g_score.get(nb, float("inf")):
                    g_score[nb] = new_g
                    parents[nb] = node
                    f = new_g + self.manhattan(nb, end)
                    heapq.heappush(self.priority_queue, (f, new_g, next(counter), nb))
        elapsed = time.perf_counter() - t0
        return make_search_result(parents, end, found, explored, elapsed)
