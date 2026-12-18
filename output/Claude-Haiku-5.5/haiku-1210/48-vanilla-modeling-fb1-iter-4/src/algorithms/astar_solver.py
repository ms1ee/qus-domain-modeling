"""A* pathfinding with a Manhattan-distance heuristic."""

import heapq
import itertools
import time

from algorithms._common import build_result, iter_neighbors, reconstruct_path, validate_endpoints


def manhattan_distance(a, b):
    """Manhattan distance between two [row, col] coordinates."""
    return abs(a[0] - b[0]) + abs(a[1] - b[1])


class AStarSolver:
    """Finds an optimal path using A* with a priority queue.

    The Manhattan heuristic is admissible and consistent on 4-connected grids
    with unit step costs, so the returned path has the same length as BFS.
    """

    algorithm_name = "astar"
    heuristic_name = "manhattan"

    def solve(self, maze_matrix, start_point, end_point):
        maze, start, end = validate_endpoints(maze_matrix, start_point, end_point)
        t0 = time.perf_counter()

        counter = itertools.count()
        heap = [(manhattan_distance(start, end), 0, next(counter), start)]
        g_cost = {start: 0}
        parents = {start: None}
        closed = set()
        explored = 0
        found = False

        while heap:
            _, g, _, node = heapq.heappop(heap)
            if node in closed:
                continue
            closed.add(node)
            explored += 1
            if node == end:
                found = True
                break
            for nb in iter_neighbors(maze, node):
                new_g = g + 1
                if nb not in g_cost or new_g < g_cost[nb]:
                    g_cost[nb] = new_g
                    parents[nb] = node
                    f = new_g + manhattan_distance(nb, end)
                    heapq.heappush(heap, (f, new_g, next(counter), nb))

        elapsed = time.perf_counter() - t0
        path = reconstruct_path(parents, end) if found else []
        return build_result(self.algorithm_name, found, path, explored, elapsed)
