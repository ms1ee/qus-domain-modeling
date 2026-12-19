"""A* pathfinding with a Manhattan-distance heuristic."""

import heapq
import itertools
import time
from typing import Any, Dict

from algorithms.common import iter_neighbors, prepare_search, reconstruct_path, to_coordinate_list
from config import PATH_VALUE


def manhattan(a, b) -> int:
    """Manhattan distance; admissible and consistent for unit-cost 4-connected grids."""
    return abs(a[0] - b[0]) + abs(a[1] - b[1])


class AStarSolver:
    """Best-first search ordered by f = g + h, returning an optimal path."""

    name = "astar"

    def solve(self, maze_matrix, start_point, end_point) -> Dict[str, Any]:
        maze, start, end = prepare_search(maze_matrix, start_point, end_point)
        is_open = maze == PATH_VALUE

        began = time.perf_counter()
        g_score = {start: 0}
        parent = {start: None}
        closed = set()
        counter = itertools.count()
        h0 = manhattan(start, end)
        heap = [(h0, h0, next(counter), start)]
        explored = 0
        found = False

        while heap:
            _f, _h, _c, node = heapq.heappop(heap)
            if node in closed:
                continue
            closed.add(node)
            explored += 1
            if node == end:
                found = True
                break
            for neighbor in iter_neighbors(node, maze.shape):
                if neighbor in closed or not is_open[neighbor]:
                    continue
                tentative = g_score[node] + 1
                if tentative < g_score.get(neighbor, float("inf")):
                    g_score[neighbor] = tentative
                    parent[neighbor] = node
                    h = manhattan(neighbor, end)
                    heapq.heappush(heap, (tentative + h, h, next(counter), neighbor))

        path = to_coordinate_list(reconstruct_path(parent, end)) if found else []
        elapsed = time.perf_counter() - began
        return {
            "algorithm": self.name,
            "found_solution": found,
            "path": path,
            "explored_nodes_count": explored,
            "path_length": len(path),
            "search_time": elapsed,
        }
