"""A* pathfinding with a Manhattan-distance heuristic."""

import heapq
import itertools
import time

from algorithms.common import (
    failure_result,
    make_result,
    neighbors,
    prepare_search,
    reconstruct_path,
)


def manhattan_distance(a, b):
    """Manhattan distance between two [row, column] coordinates."""
    return abs(a[0] - b[0]) + abs(a[1] - b[1])


def solve_astar(maze_matrix, start_point, end_point):
    """Find an optimal shortest path using A* search.

    The Manhattan heuristic is admissible and consistent on a unit-cost
    four-connected grid, so the returned path has the same length as BFS.
    Ties in f-cost are broken in favour of nodes closer to the goal.
    """
    try:
        grid, start, end = prepare_search(maze_matrix, start_point, end_point)
    except (TypeError, ValueError) as exc:
        return failure_result(str(exc))

    t_begin = time.perf_counter()
    rows, cols = grid.shape
    cells = grid.tolist()

    counter = itertools.count()
    g_score = {start: 0}
    parent = {start: None}
    closed = set()
    h_start = manhattan_distance(start, end)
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

        g_current = g_score[current]
        for n_row, n_col in neighbors(rows, cols, current[0], current[1]):
            nxt = (n_row, n_col)
            if nxt in closed or cells[n_row][n_col] != 0:
                continue
            tentative = g_current + 1
            if tentative < g_score.get(nxt, float("inf")):
                g_score[nxt] = tentative
                parent[nxt] = current
                h_next = manhattan_distance(nxt, end)
                heapq.heappush(heap, (tentative + h_next, h_next, next(counter), nxt))

    elapsed = time.perf_counter() - t_begin
    path = reconstruct_path(parent, end) if found else []
    return make_result(found, path, explored, elapsed)
