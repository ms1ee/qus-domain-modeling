"""A* pathfinding with the Manhattan distance heuristic."""

import heapq
import itertools
import time

from algorithms.common import make_result, neighbors, prepare_search, reconstruct_path


class AStarSolver:
    """Find an optimal path using A* search with a priority queue."""

    name = "astar"

    @staticmethod
    def heuristic(a, b):
        """Manhattan distance heuristic (admissible and consistent on 4-connected grids)."""
        return abs(a[0] - b[0]) + abs(a[1] - b[1])

    def solve(self, maze_matrix, start_point, end_point):
        """Return a result dict with found_solution, path, explored_nodes_count,
        path_length and search_time."""
        maze, start, end = prepare_search(maze_matrix, start_point, end_point)
        s = (start[0], start[1])
        e = (end[0], end[1])

        t0 = time.perf_counter()
        g_score = {s: 0}
        parent = {}
        closed = set()
        counter = itertools.count()
        h0 = self.heuristic(s, e)
        heap = [(h0, h0, next(counter), s)]
        explored = 0
        found = False
        while heap:
            _, _, _, node = heapq.heappop(heap)
            if node in closed:
                continue
            closed.add(node)
            explored += 1
            if node == e:
                found = True
                break
            g_node = g_score[node]
            for nb in neighbors(maze, node[0], node[1]):
                if nb in closed:
                    continue
                tentative = g_node + 1
                if tentative < g_score.get(nb, float("inf")):
                    g_score[nb] = tentative
                    parent[nb] = node
                    h = self.heuristic(nb, e)
                    heapq.heappush(heap, (tentative + h, h, next(counter), nb))
        elapsed = time.perf_counter() - t0

        path = reconstruct_path(parent, s, e) if found else []
        return make_result(self.name, path, explored, elapsed)
