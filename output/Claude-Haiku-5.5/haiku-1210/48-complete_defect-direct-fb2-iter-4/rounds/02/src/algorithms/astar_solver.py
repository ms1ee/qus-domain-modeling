"""A* pathfinding with a Manhattan-distance heuristic.

The heuristic is consistent on 4-connected unit-cost grids, so the first path
returned to the goal is optimal (same length as BFS) while typically expanding
far fewer nodes. Ties on f-cost are broken in favour of larger g (smaller h).
"""

import heapq
import itertools
import time

from algorithms.common import (
    check_search_inputs,
    make_result,
    manhattan,
    neighbors4,
    reconstruct_path,
)
from config import PASSAGE


def solve_astar(maze_matrix, start_point, end_point):
    """Find an optimal path with A* search.

    Returns:
        dict with algorithm, found_solution, path ([row, col] list),
        explored_nodes_count, path_length (number of cells), search_time
        (seconds) and error (None on success).

    Raises:
        TypeError / ValueError for invalid maze or coordinates.
    """
    maze, start, end = check_search_inputs(maze_matrix, start_point, end_point)

    began = time.perf_counter()
    counter = itertools.count()
    g_score = {start: 0}
    parent = {start: None}
    closed = set()

    h_start = manhattan(start, end)
    heap = [(h_start, h_start, next(counter), start)]
    explored = 0
    found = False

    while heap:
        _, _, _, current = heapq.heappop(heap)
        if current in closed:
            continue
        closed.add(current)
        explored += 1
        if current == end:
            found = True
            break
        for nb in neighbors4(current, maze.shape):
            if maze[nb] != PASSAGE or nb in closed:
                continue
            tentative = g_score[current] + 1
            if tentative < g_score.get(nb, float("inf")):
                g_score[nb] = tentative
                parent[nb] = current
                h = manhattan(nb, end)
                heapq.heappush(heap, (tentative + h, h, next(counter), nb))
    elapsed = time.perf_counter() - began

    path = reconstruct_path(parent, end) if found else []
    return make_result("astar", found, path, explored, elapsed)
