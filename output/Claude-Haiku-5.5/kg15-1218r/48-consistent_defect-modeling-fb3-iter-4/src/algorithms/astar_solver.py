"""A* pathfinder with a Manhattan-distance heuristic."""

import heapq
import itertools
import time

from algorithms.common import (endpoint_error, iter_neighbors, make_result,
                               prepare_search, reconstruct_path)


def manhattan_distance(a, b):
    """Return the Manhattan distance between two ``(row, col)`` tuples."""
    return abs(a[0] - b[0]) + abs(a[1] - b[1])


class AStarSolver:
    """Finds an optimal path by combining path cost with the heuristic."""

    algorithm_name = "astar"
    heuristic_name = "manhattan"

    def solve(self, maze_matrix, start_point, end_point):
        """Search for an optimal path from start to end.

        Returns:
            dict with found_solution, path (start to end), explored_nodes_count,
            path_length, search_time and error_message.

        Raises:
            ValueError: for invalid matrix or endpoint coordinates.
        """
        maze, start, end = prepare_search(maze_matrix, start_point, end_point)
        error = endpoint_error(maze, start, end)
        if error:
            return make_result([], 0, 0.0, error)

        began = time.perf_counter()
        rows, cols = maze.shape
        counter = itertools.count()
        heap = [(manhattan_distance(start, end), 0, next(counter), start)]
        g_score = {start: 0}
        parents = {}
        closed = set()
        explored = 0
        found = False

        while heap:
            _, g_cost, _, node = heapq.heappop(heap)
            if node in closed:
                continue
            closed.add(node)
            explored += 1
            if node == end:
                found = True
                break
            for neighbor in iter_neighbors(node, rows, cols):
                if maze[neighbor] != 0 or neighbor in closed:
                    continue
                tentative = g_cost + 1
                if tentative < g_score.get(neighbor, float("inf")):
                    g_score[neighbor] = tentative
                    parents[neighbor] = node
                    f_cost = tentative + manhattan_distance(neighbor, end)
                    heapq.heappush(heap, (f_cost, tentative, next(counter), neighbor))

        elapsed = time.perf_counter() - began
        path = reconstruct_path(parents, start, end) if found else []
        message = None if found else "no path exists between start and end"
        return make_result(path, explored, elapsed, message)
