"""A* pathfinder with a Manhattan-distance heuristic."""

import heapq
import itertools
import time

from algorithms._common import (
    prepare_search,
    open_grid,
    neighbours,
    manhattan,
    build_result,
)


class AStarSolver:
    """A* search. The Manhattan heuristic is admissible and consistent on a
    4-connected unit-cost grid, so the first path found to the end is optimal."""

    def solve(self, maze_matrix, start_point, end_point):
        """Search from start to end.

        Returns dict: found_solution, path (start -> end), visit_order,
        explored_nodes_count, path_length, search_time.
        """
        maze, start, end = prepare_search(maze_matrix, start_point, end_point)
        grid = open_grid(maze)
        rows, cols = maze.shape

        began = time.perf_counter()
        counter = itertools.count()
        g_score = {start: 0}
        parent = {start: None}
        closed = set()
        visit_order = []
        h_start = manhattan(start, end)
        heap = [(h_start, h_start, next(counter), start)]  # (f, h, tie, node)
        found = False

        while heap:
            _, _, _, node = heapq.heappop(heap)
            if node in closed:
                continue
            closed.add(node)
            visit_order.append(node)
            if node == end:
                found = True
                break
            g_node = g_score[node]
            for nb in neighbours(node[0], node[1], rows, cols):
                if not grid[nb[0]][nb[1]] or nb in closed:
                    continue
                tentative_g = g_node + 1
                if nb not in g_score or tentative_g < g_score[nb]:
                    g_score[nb] = tentative_g
                    parent[nb] = node
                    h_nb = manhattan(nb, end)
                    heapq.heappush(heap, (tentative_g + h_nb, h_nb, next(counter), nb))
        elapsed = time.perf_counter() - began
        return build_result(found, parent, start, end, visit_order, elapsed)
