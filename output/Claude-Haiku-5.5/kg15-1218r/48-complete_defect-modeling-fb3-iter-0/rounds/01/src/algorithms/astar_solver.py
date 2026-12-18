"""A* pathfinder with Manhattan distance heuristic."""

from __future__ import annotations

import heapq
import itertools
import time
from typing import List

from algorithms.common import (
    SearchResult,
    manhattan_distance,
    open_neighbors,
    path_length_of,
    prepare_search_inputs,
    reconstruct_path,
)


class AStarSolver:
    """Find an optimal path using A* search with a priority queue.

    Attributes:
        priority_queue: heap of (f, h, counter, node) entries.
        heuristic: name of the heuristic function in use.
    """

    algorithm_name = "astar"
    heuristic = "manhattan"

    def __init__(self):
        self.priority_queue: List = []

    def solve(self, maze_matrix, start_point, end_point) -> SearchResult:
        """Search for an optimal path from start_point to end_point.

        Raises:
            ValueError / TypeError for invalid maze or points.
        """
        maze, start, end = prepare_search_inputs(maze_matrix, start_point, end_point)
        began = time.perf_counter()

        counter = itertools.count()
        best_g = {start: 0}
        parent = {}
        closed = set()
        h_start = manhattan_distance(start, end)
        self.priority_queue = [(h_start, h_start, next(counter), start)]
        explored = 0
        found = False

        while self.priority_queue:
            _, _, _, node = heapq.heappop(self.priority_queue)
            if node in closed:
                continue
            closed.add(node)
            explored += 1
            if node == end:
                found = True
                break
            g_node = best_g[node]
            for nb in open_neighbors(maze, node):
                if nb in closed:
                    continue
                tentative = g_node + 1
                if tentative < best_g.get(nb, float("inf")):
                    best_g[nb] = tentative
                    parent[nb] = node
                    h = manhattan_distance(nb, end)
                    heapq.heappush(self.priority_queue, (tentative + h, h, next(counter), nb))

        elapsed = time.perf_counter() - began
        path = reconstruct_path(parent, start, end) if found else []
        return SearchResult(
            found=found,
            path=path,
            nodes_explored=explored,
            search_time=elapsed,
            path_length=path_length_of(path),
        )
