"""A* path finding with Manhattan distance heuristic."""

import heapq
import itertools
import time

from algorithms.common import build_result, open_neighbors, as_point, manhattan


def solve_astar(maze, start, end):
    """Find an optimal shortest path with A*.

    Returns dict: found, path, explored_nodes_count, search_time, path_length.
    """
    t0 = time.perf_counter()
    start = as_point(start)
    end = as_point(end)

    counter = itertools.count()
    g_score = {start: 0}
    parents = {start: None}
    closed = set()
    heap = [(manhattan(start, end), 0, next(counter), start)]
    explored = 0
    found = False

    while heap:
        _, g, _, node = heapq.heappop(heap)
        if node in closed:
            continue
        closed.add(node)
        explored += 1
        if node == end:
            found = True
            break
        for nb in open_neighbors(maze, node[0], node[1]):
            new_g = g + 1
            if new_g < g_score.get(nb, float("inf")):
                g_score[nb] = new_g
                parents[nb] = node
                heapq.heappush(
                    heap, (new_g + manhattan(nb, end), new_g, next(counter), nb)
                )

    return build_result(found, parents, end, explored, time.perf_counter() - t0)
