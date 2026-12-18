"""A* pathfinding with a Manhattan distance heuristic."""

import heapq
import itertools
import time

from common import make_result, neighbors, prepare_search, reconstruct_path


def manhattan(a, b):
    """Manhattan distance heuristic (admissible for 4-connected unit-cost grids)."""
    return abs(a[0] - b[0]) + abs(a[1] - b[1])


class AStarSolver:
    """Priority-queue based A* search returning an optimal path."""

    name = "astar"

    def solve(self, maze_matrix, start_point, end_point):
        """Search for an optimal path from start to end."""
        try:
            maze, start, end = prepare_search(maze_matrix, start_point, end_point)
        except ValueError as exc:
            return make_result(False, [], 0, 0.0, error=str(exc))

        began = time.perf_counter()
        counter = itertools.count()
        open_heap = [(manhattan(start, end), 0, next(counter), start)]
        g_score = {start: 0}
        parent = {start: None}
        closed = set()
        explored = 0
        found = False
        while open_heap:
            _, g_cost, _, node = heapq.heappop(open_heap)
            if node in closed:
                continue
            closed.add(node)
            explored += 1
            if node == end:
                found = True
                break
            for nb in neighbors(maze.shape, node):
                if nb in closed or maze[nb] != 0:
                    continue
                new_g = g_cost + 1
                if new_g < g_score.get(nb, float("inf")):
                    g_score[nb] = new_g
                    parent[nb] = node
                    heapq.heappush(
                        open_heap,
                        (new_g + manhattan(nb, end), new_g, next(counter), nb),
                    )
        elapsed = time.perf_counter() - began

        path = reconstruct_path(parent, end) if found else []
        return make_result(found, path, explored, elapsed)
