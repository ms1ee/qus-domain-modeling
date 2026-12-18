"""A* pathfinding with a Manhattan-distance heuristic.

With unit step costs and a consistent heuristic, A* returns an optimal path
whose length equals BFS's, while typically expanding far fewer nodes.
"""

import heapq
import itertools
import time
from typing import Sequence

import numpy as np

from utils.grid import build_result, open_neighbors, reconstruct_path


def _manhattan(a, b) -> int:
    return abs(a[0] - b[0]) + abs(a[1] - b[1])


def solve_astar(maze_matrix: np.ndarray, start_point: Sequence[int], end_point: Sequence[int]) -> dict:
    """Find an optimal path with A* search.

    Returns:
        dict with found_solution, path, explored_nodes_count, path_length, search_time.
    """
    maze = np.asarray(maze_matrix)
    start = (int(start_point[0]), int(start_point[1]))
    end = (int(end_point[0]), int(end_point[1]))

    t0 = time.perf_counter()
    g_score = {start: 0}
    parent = {}
    closed = set()
    counter = itertools.count()
    h0 = _manhattan(start, end)
    # Heap entries: (f = g + h, h, tie-breaker, node)
    heap = [(h0, h0, next(counter), start)]
    explored = 0
    found = False

    while heap:
        _f, _h, _, node = heapq.heappop(heap)
        if node in closed:
            continue
        closed.add(node)
        explored += 1
        if node == end:
            found = True
            break
        g = g_score[node]
        for nb in open_neighbors(maze, node):
            if nb in closed:
                continue
            tentative = g + 1
            if tentative < g_score.get(nb, float("inf")):
                g_score[nb] = tentative
                parent[nb] = node
                h = _manhattan(nb, end)
                heapq.heappush(heap, (tentative + h, h, next(counter), nb))

    elapsed = time.perf_counter() - t0
    path = reconstruct_path(parent, start, end) if found else []
    return build_result(found, path, explored, elapsed)
