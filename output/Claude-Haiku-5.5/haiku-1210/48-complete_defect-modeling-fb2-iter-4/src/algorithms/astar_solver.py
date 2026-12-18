"""A* path finder with Manhattan distance heuristic."""

import heapq
import math
import time
from typing import Dict, Set

from algorithms.common import (
    Coordinate,
    build_search_result,
    passable_neighbors,
    prepare_search_inputs,
    reconstruct_path,
)


def manhattan_distance(a: Coordinate, b: Coordinate) -> int:
    """Admissible and consistent heuristic for unit-cost 4-connected grids."""
    return abs(a[0] - b[0]) + abs(a[1] - b[1])


class AStarSolver:
    """Heuristic best-first search returning an optimal path."""

    algorithm_name = "astar"

    def solve(self, maze_matrix, start_point, end_point) -> Dict[str, object]:
        maze, start, end = prepare_search_inputs(maze_matrix, start_point, end_point)
        grid = maze.tolist()
        rows, cols = maze.shape

        began = time.perf_counter()
        g_score = {start: 0}
        parent = {start: None}
        closed: Set[Coordinate] = set()
        counter = 0
        # Heap entries: (f, -g, counter, node); ties prefer deeper nodes.
        heap = [(manhattan_distance(start, end), 0, counter, start)]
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
            g = g_score[node]
            for nb in passable_neighbors(grid, rows, cols, node):
                if nb in closed:
                    continue
                new_g = g + 1
                if new_g < g_score.get(nb, math.inf):
                    g_score[nb] = new_g
                    parent[nb] = node
                    counter += 1
                    f = new_g + manhattan_distance(nb, end)
                    heapq.heappush(heap, (f, -new_g, counter, nb))
        elapsed = time.perf_counter() - began

        path = reconstruct_path(parent, end) if found else []
        return build_search_result(self.algorithm_name, found, path, explored, elapsed)
