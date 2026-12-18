"""A* path finding with a Manhattan-distance heuristic.

Priority is f = g + h where g is the true cost from start and h is the
Manhattan distance to the end. On a 4-connected unit-cost grid this
heuristic is consistent, so the first path returned is optimal and has the
same length as BFS, while typically expanding far fewer nodes.
"""

import heapq
import itertools
import time

from algorithms.common import iter_neighbors, make_result, prepare_search, reconstruct_path


def manhattan_distance(a, b):
    """Return the Manhattan distance between two [row, col] points."""
    return abs(a[0] - b[0]) + abs(a[1] - b[1])


def solve_astar(maze_matrix, start_point, end_point):
    """Find an optimal path from start to end with A*.

    Returns:
        dict: found_solution, path, explored_nodes_count, path_length, search_time.

    Raises:
        ValueError: If inputs are invalid.
    """
    grid, rows, cols, start, end = prepare_search(maze_matrix, start_point, end_point)
    began = time.perf_counter()

    counter = itertools.count()
    h_start = manhattan_distance(start, end)
    heap = [(h_start, h_start, next(counter), start)]
    g_score = {start: 0}
    parents = {start: None}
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
        g = g_score[node]
        for nb in iter_neighbors(grid, rows, cols, node):
            if nb in closed:
                continue
            tentative = g + 1
            if tentative < g_score.get(nb, float("inf")):
                g_score[nb] = tentative
                parents[nb] = node
                h = manhattan_distance(nb, end)
                heapq.heappush(heap, (tentative + h, h, next(counter), nb))

    elapsed = time.perf_counter() - began
    path = reconstruct_path(parents, end) if found else []
    return make_result(found, path, explored, elapsed)
