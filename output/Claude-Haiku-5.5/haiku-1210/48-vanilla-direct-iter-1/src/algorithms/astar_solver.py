"""A* pathfinding with an admissible Manhattan-distance heuristic."""

import heapq
import itertools
import math
import time

from utils.grid import build_result, neighbors, prepare_search, reconstruct_path


def manhattan_distance(a, b):
    """Return the Manhattan distance between two [row, col] points."""
    return abs(a[0] - b[0]) + abs(a[1] - b[1])


def solve_astar(maze_matrix, start_point, end_point):
    """Find an optimal path from start to end using A* search.

    Priority is f = g + h, where g is the exact number of steps so far and
    h is the Manhattan distance to the goal (admissible on a 4-connected grid,
    so the returned path is optimal).

    Args:
        maze_matrix: 2D matrix, 0 = path, 1 = wall.
        start_point: [row, col] start coordinate.
        end_point: [row, col] end coordinate.

    Returns:
        dict with found_solution, path, explored_nodes_count, search_time, path_length.

    Raises:
        ValueError: On invalid maze or coordinates.
    """
    maze, start, end = prepare_search(maze_matrix, start_point, end_point)
    t0 = time.perf_counter()

    counter = itertools.count()
    g_score = {start: 0}
    parent = {start: None}
    closed = set()
    heap = [(manhattan_distance(start, end), 0, next(counter), start)]
    found = False

    while heap:
        _, g_cur, _, cur = heapq.heappop(heap)
        if cur in closed:
            continue
        closed.add(cur)
        if cur == end:
            found = True
            break
        for nb in neighbors(maze, *cur):
            if nb in closed:
                continue
            new_g = g_cur + 1
            if new_g < g_score.get(nb, math.inf):
                g_score[nb] = new_g
                parent[nb] = cur
                f = new_g + manhattan_distance(nb, end)
                heapq.heappush(heap, (f, new_g, next(counter), nb))

    path = reconstruct_path(parent, end) if found else []
    elapsed = time.perf_counter() - t0
    return build_result(found, path, len(closed), elapsed)
