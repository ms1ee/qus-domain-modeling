"""A* pathfinding with the Manhattan distance heuristic."""

import heapq
import itertools
import time

from algorithms.common import (
    make_search_result,
    neighbors,
    prepare_search,
    reconstruct_path,
)


def _manhattan(a, b):
    return abs(a[0] - b[0]) + abs(a[1] - b[1])


def solve_astar(maze_matrix, start_point, end_point):
    """Find an optimal path with A* search.

    The Manhattan heuristic is consistent on a 4-connected grid, so the
    returned path has the same length as the BFS path.

    Returns:
        dict with found_solution, path ([row, col] list), explored_nodes_count
        (expanded nodes), path_length (steps) and search_time (seconds).
    Raises:
        ValueError / TypeError on invalid input.
    """
    open_mask, start, end = prepare_search(maze_matrix, start_point, end_point)
    if not (open_mask[start] and open_mask[end]):
        return make_search_result(False, [], 0, 0.0)

    shape = open_mask.shape
    began = time.perf_counter()
    counter = itertools.count()
    g_score = {start: 0}
    parent = {}
    closed = set()
    h0 = _manhattan(start, end)
    heap = [(h0, h0, next(counter), start)]
    found = False

    while heap:
        _, _, _, node = heapq.heappop(heap)
        if node in closed:
            continue
        closed.add(node)
        if node == end:
            found = True
            break
        g = g_score[node]
        for nb in neighbors(node, shape):
            if nb in closed or not open_mask[nb]:
                continue
            tentative = g + 1
            if tentative < g_score.get(nb, float("inf")):
                g_score[nb] = tentative
                parent[nb] = node
                h = _manhattan(nb, end)
                heapq.heappush(heap, (tentative + h, h, next(counter), nb))

    elapsed = time.perf_counter() - began
    path = reconstruct_path(parent, start, end) if found else []
    return make_search_result(found, path, len(closed), elapsed)
