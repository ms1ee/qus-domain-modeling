"""A* path finding with a Manhattan-distance heuristic."""

import heapq
import itertools
import time

from algorithms.common import as_maze_array, build_result, check_endpoints, open_neighbors, reconstruct_path


def manhattan_distance(a, b):
    """Manhattan distance heuristic (admissible and consistent on 4-connected grids)."""
    return abs(a[0] - b[0]) + abs(a[1] - b[1])


def astar_solve(maze_matrix, start_point, end_point):
    """Find an optimal path using A* with a priority queue.

    f = g + h where g is the actual cost from start and h is the Manhattan
    distance to the end. Ties on f are broken by smaller h.

    Returns:
        dict with found_solution, path (optimal, start to end), explored_nodes_count
        (nodes closed/expanded), path_length (number of cells) and search_time.
    """
    maze = as_maze_array(maze_matrix)
    start, end = check_endpoints(maze, start_point, end_point)

    began = time.perf_counter()
    counter = itertools.count()
    g_score = {start: 0}
    parent = {start: None}
    closed = set()
    h0 = manhattan_distance(start, end)
    heap = [(h0, h0, next(counter), start)]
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
        g_node = g_score[node]
        for nb in open_neighbors(maze, node):
            if nb in closed:
                continue
            tentative = g_node + 1
            if nb not in g_score or tentative < g_score[nb]:
                g_score[nb] = tentative
                parent[nb] = node
                h_nb = manhattan_distance(nb, end)
                heapq.heappush(heap, (tentative + h_nb, h_nb, next(counter), nb))

    elapsed = time.perf_counter() - began
    path = reconstruct_path(parent, end) if found else []
    return build_result(found, path, explored, elapsed)
