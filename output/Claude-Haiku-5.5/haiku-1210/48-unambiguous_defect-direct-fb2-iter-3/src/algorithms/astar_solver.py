"""A* pathfinding with a Manhattan-distance heuristic."""

import heapq
import itertools
from time import perf_counter
from typing import Any, Dict, Tuple

from algorithms.grid_utils import open_neighbors
from algorithms.search_common import build_result, failure_result, prepare_search, reconstruct_path


def manhattan(a: Tuple[int, int], b: Tuple[int, int]) -> int:
    """Manhattan distance heuristic (admissible and consistent on a unit grid)."""
    return abs(a[0] - b[0]) + abs(a[1] - b[1])


class AStarSolver:
    """Find an optimal path using A* with a priority queue."""

    algorithm_name = "astar"

    def solve(self, maze_matrix, start_point, end_point) -> Dict[str, Any]:
        """Search for an optimal path from start_point to end_point.

        Args:
            maze_matrix: Maze matrix (0 = path, 1 = wall).
            start_point: [row, column] start coordinate.
            end_point: [row, column] end coordinate.

        Returns:
            Dict with found_solution, path, explored_nodes_count,
            path_length, search_time and error.
        """
        began = perf_counter()
        try:
            maze, start, end = prepare_search(maze_matrix, start_point, end_point)
        except ValueError as exc:
            return failure_result(str(exc), perf_counter() - began)

        grid = maze.tolist()
        counter = itertools.count()
        h_start = manhattan(start, end)
        heap = [(h_start, h_start, next(counter), start)]
        g_score = {start: 0}
        parent = {start: None}
        closed = set()
        explored = 0
        found = False

        while heap:
            _, _, _, node = heapq.heappop(heap)
            if node in closed:
                continue
            closed.add(node)
            explored += 1
            if node == end:
                found = True
                break
            for neighbour in open_neighbors(grid, node[0], node[1]):
                if neighbour in closed:
                    continue
                tentative = g_score[node] + 1
                if tentative < g_score.get(neighbour, float("inf")):
                    g_score[neighbour] = tentative
                    parent[neighbour] = node
                    h_val = manhattan(neighbour, end)
                    heapq.heappush(heap, (tentative + h_val, h_val, next(counter), neighbour))

        path = reconstruct_path(parent, end) if found else []
        return build_result(found, path, explored, perf_counter() - began)
