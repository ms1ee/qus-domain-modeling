"""A* pathfinding with a Manhattan-distance heuristic."""

import heapq
import itertools
import time

import numpy as np

from algorithms._common import (
    check_endpoints,
    free_mask,
    free_neighbors,
    make_result,
    manhattan_distance,
    reconstruct_path,
    validate_grid,
)


class AStarSolver:
    """Heuristic best-first search returning an optimal shortest path.

    The Manhattan distance is admissible and consistent on 4-connected grids
    with unit step costs, so the first path found to the goal is optimal.
    path_length is the number of coordinates in the returned path.
    """

    algorithm_name = "astar"
    heuristic = "manhattan"

    def __init__(self):
        self.priority_queue = []

    def solve(self, maze_matrix, start_point, end_point):
        grid = validate_grid(maze_matrix)
        start, end = check_endpoints(grid, start_point, end_point)
        free = free_mask(grid)
        counter = itertools.count()
        g_score = {start: 0}
        parent = {start: None}
        closed = set()
        explored = 0
        found = False

        h0 = manhattan_distance(start, end)
        self.priority_queue = [(h0, h0, next(counter), start)]
        t0 = time.perf_counter()
        while self.priority_queue:
            _, _, _, node = heapq.heappop(self.priority_queue)
            if node in closed:
                continue
            closed.add(node)
            explored += 1
            if node == end:
                found = True
                break
            g_node = g_score[node]
            for nb in free_neighbors(free, node):
                if nb in closed:
                    continue
                tentative = g_node + 1
                if tentative < g_score.get(nb, float("inf")):
                    g_score[nb] = tentative
                    parent[nb] = node
                    h = manhattan_distance(nb, end)
                    heapq.heappush(self.priority_queue,
                                   (tentative + h, h, next(counter), nb))
        elapsed = time.perf_counter() - t0

        visited = np.zeros(grid.shape, dtype=bool)
        for r, c in closed:
            visited[r, c] = True
        path = reconstruct_path(parent, end) if found else []
        return make_result(found, path, explored, elapsed, visited)
