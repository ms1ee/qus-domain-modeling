"""A* path finder with a Manhattan-distance heuristic."""

import heapq
import itertools
import time

from algorithms.common import make_result, open_neighbors, prepare_inputs, reconstruct_path


def manhattan_distance(a, b):
    """Admissible and consistent heuristic for 4-connected grids."""
    return abs(a[0] - b[0]) + abs(a[1] - b[1])


class AStarSolver:
    """Finds an optimal path using a priority queue ordered by f = g + h."""

    name = "astar"

    def solve(self, maze_matrix, start_point, end_point):
        """Search for an optimal path from start_point to end_point.

        Returns:
            dict with keys algorithm, found_solution, path (list of [row, col]),
            explored_nodes_count, path_length, search_time, error.
        """
        try:
            grid, start, end = prepare_inputs(maze_matrix, start_point, end_point)
        except (TypeError, ValueError) as exc:
            return make_result(self.name, False, [], 0, 0.0, str(exc))

        began = time.perf_counter()
        counter = itertools.count()
        g_score = {start: 0}
        parent = {start: None}
        closed = set()
        heap = [(manhattan_distance(start, end), 0, next(counter), start)]
        explored = 0
        found = False

        while heap:
            _, g_cur, _, current = heapq.heappop(heap)
            if current in closed:
                continue
            closed.add(current)
            explored += 1
            if current == end:
                found = True
                break
            for nb in open_neighbors(grid, current):
                tentative = g_cur + 1
                if nb not in closed and (nb not in g_score or tentative < g_score[nb]):
                    g_score[nb] = tentative
                    parent[nb] = current
                    f = tentative + manhattan_distance(nb, end)
                    heapq.heappush(heap, (f, tentative, next(counter), nb))

        elapsed = time.perf_counter() - began
        path = reconstruct_path(parent, end) if found else []
        return make_result(self.name, found, path, explored, elapsed)
