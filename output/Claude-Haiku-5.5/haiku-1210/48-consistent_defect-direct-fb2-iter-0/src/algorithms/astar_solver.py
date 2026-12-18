"""A* pathfinding with a Manhattan-distance heuristic (admissible and consistent)."""

import heapq
import itertools
import time

from utils.grid import make_result, neighbors, reconstruct_path


def _manhattan(node, end):
    return abs(node[0] - end[0]) + abs(node[1] - end[1])


def solve(maze_matrix, start, end):
    """Search for an optimal path from start to end with A*."""
    begin = time.perf_counter()
    g_score = {start: 0}
    parent = {start: None}
    closed = set()
    visit_order = []
    counter = itertools.count()
    h_start = _manhattan(start, end)
    heap = [(h_start, h_start, next(counter), start)]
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
        for nb in neighbors(maze_matrix, node):
            tentative = g_score[node] + 1
            if nb not in closed and (nb not in g_score or tentative < g_score[nb]):
                g_score[nb] = tentative
                parent[nb] = node
                h_nb = _manhattan(nb, end)
                heapq.heappush(heap, (tentative + h_nb, h_nb, next(counter), nb))

    elapsed = time.perf_counter() - begin
    path = reconstruct_path(parent, end) if found else []
    return make_result(found, path, visit_order, len(visit_order), elapsed)
