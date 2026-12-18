"""A* pathfinding with a Manhattan-distance heuristic."""

import heapq
import itertools
import time

import numpy as np

from algorithms.base import PathResult, PathSolver, open_neighbors, reconstruct_path


def manhattan(a, b) -> int:
    """Manhattan distance between two [row, col] points."""
    return abs(a[0] - b[0]) + abs(a[1] - b[1])


class AStarSolver(PathSolver):
    """Best-first search ordered by f = g + h. Optimal for unit-cost grids
    because the Manhattan heuristic is consistent."""

    algorithm_name = "astar"
    heuristic = "manhattan"

    def __init__(self):
        super().__init__()
        self.priority_queue = []

    def solve(self, maze_matrix, start_point, end_point) -> PathResult:
        maze = np.asarray(maze_matrix)
        start = self._as_tuple(start_point)
        end = self._as_tuple(end_point)

        began = time.perf_counter()
        self.visit_status = np.zeros(maze.shape, dtype=np.uint8)
        counter = itertools.count()
        g_score = {start: 0}
        parents = {start: None}
        closed = set()
        heap = [(manhattan(start, end), 0, next(counter), start)]
        self.priority_queue = heap
        explored = 0
        found = False

        while heap:
            _f, g_node, _tie, node = heapq.heappop(heap)
            if node in closed:
                continue
            closed.add(node)
            self.visit_status[node] = 1
            explored += 1
            if node == end:
                found = True
                break
            for nb in open_neighbors(maze, node[0], node[1]):
                if nb in closed:
                    continue
                tentative = g_node + 1
                if tentative < g_score.get(nb, float("inf")):
                    g_score[nb] = tentative
                    parents[nb] = node
                    heapq.heappush(heap, (tentative + manhattan(nb, end), tentative, next(counter), nb))

        elapsed = time.perf_counter() - began
        if not found:
            return PathResult(path=[], nodes_explored=explored, search_time=elapsed, path_length=0, found=False)
        path = reconstruct_path(parents, end)
        return PathResult(path=path, nodes_explored=explored, search_time=elapsed,
                          path_length=len(path), found=True)
