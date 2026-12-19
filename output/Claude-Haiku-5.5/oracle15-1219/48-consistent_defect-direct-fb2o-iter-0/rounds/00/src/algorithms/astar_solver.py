"""A* pathfinding with a Manhattan-distance heuristic."""

import heapq
import time

from .common import make_result, neighbors_of, prepare_search, reconstruct_path


def _manhattan(a, b):
    return abs(a[0] - b[0]) + abs(a[1] - b[1])


def astar_solve(maze_matrix, start_point, end_point):
    """Find an optimal path with A* (Manhattan heuristic, admissible and consistent
    on 4-connected grids with unit step costs).

    Returns a dict with found_solution, path (start -> end), explored_nodes_count,
    path_length, search_time and visit_order (expanded nodes in order).
    """
    grid, start, end = prepare_search(maze_matrix, start_point, end_point)

    t0 = time.perf_counter()
    g_score = {start: 0}
    parent = {start: None}
    closed = set()
    visit_order = []
    h_start = _manhattan(start, end)
    heap = [(h_start, h_start, 0, start)]  # (f, h, tie-breaker, node)
    counter = 1
    found = False

    while heap:
        _, _, _, node = heapq.heappop(heap)
        if node in closed:
            continue
        closed.add(node)
        visit_order.append(node)
        if node == end:
            found = True
            break
        for nb in neighbors_of(grid, node[0], node[1]):
            if nb in closed:
                continue
            tentative = g_score[node] + 1
            if tentative < g_score.get(nb, float("inf")):
                g_score[nb] = tentative
                parent[nb] = node
                h_nb = _manhattan(nb, end)
                heapq.heappush(heap, (tentative + h_nb, h_nb, counter, nb))
                counter += 1
    elapsed = time.perf_counter() - t0

    path = reconstruct_path(parent, end) if found else []
    return make_result("astar", found, path, len(visit_order), elapsed, visit_order)
