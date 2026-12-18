"""A* pathfinding with a priority queue and an admissible heuristic."""

import heapq
import math
import time

import numpy as np

from algorithms.common import (
    make_error_result,
    make_result,
    open_neighbors,
    prepare_search,
    reconstruct_path,
)

HEURISTICS = ("manhattan", "euclidean")


class AStarSolver:
    """Finds an optimal shortest path using A* search."""

    name = "astar"

    def __init__(self, heuristic="manhattan"):
        if heuristic not in HEURISTICS:
            raise ValueError(f"heuristic must be one of {HEURISTICS}, got '{heuristic}'")
        self.heuristic = heuristic

    def _estimate(self, cell, goal):
        d_row = abs(cell[0] - goal[0])
        d_col = abs(cell[1] - goal[1])
        if self.heuristic == "manhattan":
            return float(d_row + d_col)
        return math.hypot(d_row, d_col)

    def solve(self, maze_matrix, start_point, end_point):
        maze, start, end, error = prepare_search(maze_matrix, start_point, end_point)
        if error is not None:
            return make_error_result(self.name, error)

        began = time.perf_counter()
        g_score = {start: 0}
        parent = {}
        closed = set()
        counter = 0
        h_start = self._estimate(start, end)
        heap = [(h_start, h_start, counter, start)]
        explored = 0
        found = False

        while heap:
            _, _, _, current = heapq.heappop(heap)
            if current in closed:
                continue
            closed.add(current)
            explored += 1
            if current == end:
                found = True
                break
            for neighbour in open_neighbors(maze, current):
                if neighbour in closed:
                    continue
                tentative = g_score[current] + 1
                if tentative < g_score.get(neighbour, float("inf")):
                    g_score[neighbour] = tentative
                    parent[neighbour] = current
                    counter += 1
                    h_value = self._estimate(neighbour, end)
                    heapq.heappush(heap, (tentative + h_value, h_value, counter, neighbour))

        elapsed = time.perf_counter() - began
        visited = np.zeros(maze.shape, dtype=bool)
        for row, col in closed:
            visited[row, col] = True
        path = reconstruct_path(parent, start, end) if found else []
        return make_result(self.name, path, explored, elapsed, found, visited)
