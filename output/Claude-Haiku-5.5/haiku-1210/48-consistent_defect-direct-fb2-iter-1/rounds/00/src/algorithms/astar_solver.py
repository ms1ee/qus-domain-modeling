"""A* pathfinding with a Manhattan-distance heuristic."""

import heapq
import itertools
import time

from algorithms.common import (
    check_maze_matrix,
    make_result,
    open_neighbors,
    reconstruct_path,
    validate_endpoints,
)


def manhattan_distance(a, b):
    """Admissible and consistent heuristic for 4-connected unit-cost grids."""
    return abs(a[0] - b[0]) + abs(a[1] - b[1])


class AStarSolver:
    """A* search returning an optimal path (end -> start)."""

    def solve(self, maze_matrix, start_point, end_point):
        """Search for an optimal path.

        Returns:
            dict with found_solution, path (end -> start list of [row, col]),
            explored_nodes_count, path_length, search_time and visited_order.
        """
        maze = check_maze_matrix(maze_matrix)
        start, end = validate_endpoints(maze, start_point, end_point)

        began = time.perf_counter()
        counter = itertools.count()
        h_start = manhattan_distance(start, end)
        heap = [(h_start, h_start, next(counter), start)]
        g_score = {start: 0}
        parents = {start: None}
        closed = set()
        visited_order = []
        found = False
        while heap:
            _, h_cur, _, current = heapq.heappop(heap)
            if current in closed:
                continue
            closed.add(current)
            visited_order.append([current[0], current[1]])
            if current == end:
                found = True
                break
            for neighbor in open_neighbors(maze, current):
                tentative_g = g_score[current] + 1
                if neighbor not in g_score or tentative_g < g_score[neighbor]:
                    g_score[neighbor] = tentative_g
                    parents[neighbor] = current
                    h_val = manhattan_distance(neighbor, end)
                    heapq.heappush(heap, (tentative_g + h_val, h_val, next(counter), neighbor))
        elapsed = time.perf_counter() - began

        path = reconstruct_path(parents, end) if found else []
        return make_result(found, path, len(closed), elapsed, visited_order)
