"""A* pathfinding with the Manhattan distance heuristic."""

import heapq
import itertools
import time

from algorithms.common import build_search_result, open_neighbors, prepare_search, to_open_grid


def manhattan(a, b):
    """Manhattan distance heuristic between two [row, col] coordinates."""
    return abs(a[0] - b[0]) + abs(a[1] - b[1])


def astar_search(maze_matrix, start_point, end_point):
    """Find an optimal path with A*.

    The Manhattan heuristic is admissible and consistent on a unit-cost grid,
    so the returned path is a shortest path (same length as BFS). Ties in f
    are broken in favour of larger g to reduce expansions.

    Returns a dict with found_solution, path, explored_nodes_count,
    path_length, search_time and algorithm.
    """
    maze, start, end = prepare_search(maze_matrix, start_point, end_point)
    open_grid = to_open_grid(maze)

    began = time.perf_counter()
    counter = itertools.count()
    g_score = {start: 0}
    parents = {start: None}
    closed = set()
    heap = [(manhattan(start, end), 0, next(counter), start)]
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
        g_here = g_score[node]
        for nb in open_neighbors(open_grid, node):
            if nb in closed:
                continue
            tentative = g_here + 1
            if nb not in g_score or tentative < g_score[nb]:
                g_score[nb] = tentative
                parents[nb] = node
                f = tentative + manhattan(nb, end)
                heapq.heappush(heap, (f, -tentative, next(counter), nb))

    elapsed = time.perf_counter() - began
    return build_search_result("astar", found, parents, end, explored, elapsed)
