"""A* pathfinder using a Manhattan-distance heuristic."""

from __future__ import annotations

import heapq
import itertools
from typing import Any, Dict, List, Optional, Tuple

import numpy as np

from algorithms.common import (
    Coord,
    build_search_result,
    check_search_inputs,
    manhattan_distance,
    open_neighbors,
    reconstruct_path,
    start_timer,
)


class AStarSolver:
    """Find an optimal path with A* search.

    Uses ``f = g + h`` where ``g`` is the true step cost from the start and
    ``h`` is the Manhattan distance to the end. On a 4-connected grid with unit
    costs this heuristic is consistent, so the first time the goal is expanded
    the path is optimal (same length as BFS). Ties on ``f`` prefer larger ``g``
    to reduce the number of expanded nodes.
    """

    name = "astar"

    def solve(self, maze_matrix: Any, start_point: Any, end_point: Any) -> Dict[str, Any]:
        """Search for an optimal path from ``start_point`` to ``end_point``.

        Returns:
            Dictionary with ``found_solution``, ``path`` (list of [row, col]),
            ``explored_nodes_count``, ``path_length`` and ``search_time``.

        Raises:
            ValueError, TypeError: On invalid inputs.
        """
        matrix, start, end = check_search_inputs(maze_matrix, start_point, end_point)
        began = start_timer()

        counter = itertools.count()
        closed = np.zeros(matrix.shape, dtype=bool)
        g_score: Dict[Coord, int] = {start: 0}
        parent: Dict[Coord, Optional[Coord]] = {start: None}
        heap: List[Tuple[int, int, int, Coord]] = [
            (manhattan_distance(start, end), 0, next(counter), start)
        ]
        explored = 0
        found = False

        while heap:
            _, neg_g, _, node = heapq.heappop(heap)
            if closed[node[0], node[1]]:
                continue
            closed[node[0], node[1]] = True
            explored += 1
            if node == end:
                found = True
                break
            node_g = g_score[node]
            for neighbour in open_neighbors(matrix, node):
                if closed[neighbour[0], neighbour[1]]:
                    continue
                tentative_g = node_g + 1
                if neighbour not in g_score or tentative_g < g_score[neighbour]:
                    g_score[neighbour] = tentative_g
                    parent[neighbour] = node
                    f_score = tentative_g + manhattan_distance(neighbour, end)
                    heapq.heappush(heap, (f_score, -tentative_g, next(counter), neighbour))

        elapsed = start_timer() - began
        path = reconstruct_path(parent, end) if found else []
        return build_search_result(found, path, explored, elapsed)
