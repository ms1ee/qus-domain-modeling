"""A* pathfinder with Manhattan distance heuristic."""

import heapq
import itertools
from time import perf_counter

from .common import (
    DIRECTIONS,
    PATH_VALUE,
    make_solver_result,
    manhattan,
    prepare_solver_inputs,
    reconstruct_path,
)


def solve_astar(maze_matrix, start_point, end_point):
    """Find an optimal path with A* search.

    f(n) = g(n) + h(n), where g is the number of steps from the start and
    h is the Manhattan distance to the end (admissible and consistent on a
    4-connected grid, so the returned path is optimal).

    Ties in f are broken in favour of larger g (deeper nodes), which reduces
    the number of expanded nodes.

    Returns a dict with found_solution, path, explored_nodes_count,
    path_length (number of steps) and search_time (seconds).
    """
    maze, start, end = prepare_solver_inputs(maze_matrix, start_point, end_point)
    began = perf_counter()
    rows, cols = maze.shape
    counter = itertools.count()
    g_score = {start: 0}
    parent = {start: None}
    closed = set()
    h0 = manhattan(start, end)
    # Heap entries: (f, -g, tie-breaker, node).
    heap = [(h0, 0, next(counter), start)]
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
        r, c = node
        for dr, dc in DIRECTIONS:
            nr, nc = r + dr, c + dc
            nxt = (nr, nc)
            if not (0 <= nr < rows and 0 <= nc < cols) or maze[nr, nc] != PATH_VALUE:
                continue
            if nxt in closed:
                continue
            tentative = g_score[node] + 1
            if nxt not in g_score or tentative < g_score[nxt]:
                g_score[nxt] = tentative
                parent[nxt] = node
                h = manhattan(nxt, end)
                heapq.heappush(heap, (tentative + h, -tentative, next(counter), nxt))

    path = reconstruct_path(parent, end) if found else []
    return make_solver_result("astar", path, explored, began)
