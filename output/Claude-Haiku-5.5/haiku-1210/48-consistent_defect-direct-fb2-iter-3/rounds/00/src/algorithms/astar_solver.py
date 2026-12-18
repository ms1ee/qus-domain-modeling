"""A* pathfinding with the Manhattan distance heuristic.

Manhattan distance is admissible and consistent on a 4-connected unit-cost
grid, so the first time the goal is expanded the path is optimal and has the
same length as the BFS result.
"""

import heapq
import itertools
import time

from utils.grid_utils import (
    build_result,
    iter_open_neighbors,
    prepare_search,
    reconstruct_path,
)


def solve_astar(maze_matrix, start_point, end_point):
    """Find an optimal path with A*.

    Returns a dict with found_solution, path (start -> end list of [row, col]),
    explored_nodes_count (expanded nodes), path_length (number of cells in
    path), search_time and visit_order (expansion order).

    Raises:
        ValueError: on invalid maze, points or endpoints that are walls.
    """
    maze, start, end, mask = prepare_search(maze_matrix, start_point, end_point)
    end_r, end_c = end

    def heuristic(node):
        return abs(node[0] - end_r) + abs(node[1] - end_c)

    began = time.perf_counter()
    counter = itertools.count()
    g_score = {start: 0}
    parent = {start: None}
    closed = set()
    visit_order = []
    found = False

    h_start = heuristic(start)
    # Heap entries: (f = g + h, h, tie-breaker, node)
    heap = [(h_start, h_start, next(counter), start)]

    while heap:
        _, _, _, node = heapq.heappop(heap)
        if node in closed:
            continue
        closed.add(node)
        visit_order.append(node)
        if node == end:
            found = True
            break
        g = g_score[node]
        for nb in iter_open_neighbors(mask, node):
            tentative = g + 1
            if tentative < g_score.get(nb, float("inf")):
                g_score[nb] = tentative
                parent[nb] = node
                h_nb = heuristic(nb)
                heapq.heappush(heap, (tentative + h_nb, h_nb, next(counter), nb))

    elapsed = time.perf_counter() - began
    path = reconstruct_path(parent, end) if found else []
    return build_result(found, path, len(visit_order), elapsed, visit_order)
