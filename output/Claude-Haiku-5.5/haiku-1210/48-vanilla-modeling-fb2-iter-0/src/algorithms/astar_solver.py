"""A* pathfinder with Manhattan distance heuristic."""

import heapq
import itertools
import time

import numpy as np

from algorithms.common import build_search_result, open_neighbors, reconstruct_path


def manhattan_distance(a, b):
    """Manhattan distance heuristic between two [row, column] cells."""
    return abs(a[0] - b[0]) + abs(a[1] - b[1])


class AStarSolver:
    """Finds an optimal path using A* search with a priority queue.

    Attributes:
        priority_queue: the heap used during the last search.
        heuristic: name of the heuristic function in use.
        visited: boolean visit-status matrix from the last search.
    """

    def __init__(self):
        self.priority_queue = []
        self.heuristic = "manhattan"
        self.visited = None

    def solve(self, maze_matrix, start_point, end_point):
        """Return a dict with path, nodes_explored, search_time, path_length, found."""
        maze = maze_matrix
        start = (int(start_point[0]), int(start_point[1]))
        end = (int(end_point[0]), int(end_point[1]))

        began = time.perf_counter()
        counter = itertools.count()
        g_score = {start: 0}
        parent = {}
        closed = set()
        h0 = manhattan_distance(start, end)
        self.priority_queue = [(h0, h0, next(counter), start)]
        explored = 0
        found = False

        while self.priority_queue:
            _, _, _, current = heapq.heappop(self.priority_queue)
            if current in closed:
                continue
            closed.add(current)
            explored += 1
            if current == end:
                found = True
                break
            for nb in open_neighbors(maze, current):
                if nb in closed:
                    continue
                tentative = g_score[current] + 1
                if tentative < g_score.get(nb, float("inf")):
                    g_score[nb] = tentative
                    parent[nb] = current
                    h = manhattan_distance(nb, end)
                    heapq.heappush(self.priority_queue, (tentative + h, h, next(counter), nb))

        visited = np.zeros(maze.shape, dtype=bool)
        for node in g_score:
            visited[node] = True
        self.visited = visited

        path = reconstruct_path(parent, start, end) if found else []
        elapsed = time.perf_counter() - began
        return build_search_result(path, explored, elapsed)
