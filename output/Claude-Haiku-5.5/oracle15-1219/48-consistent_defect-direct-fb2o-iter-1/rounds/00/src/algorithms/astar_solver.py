"""A* pathfinder with a Manhattan-distance heuristic."""

import heapq
import time

from utils.grid import build_result, open_neighbors, prepare_search, reconstruct_path


def solve(maze_matrix, start_point, end_point):
    """Find an optimal shortest path from start to end using A*.

    The Manhattan distance is admissible and consistent on a 4-connected
    grid with unit step costs, so the first time the end node is expanded
    the path is optimal (same length as BFS).

    Returns:
        dict with found_solution, path (start->end list of [row, col]),
        explored_nodes_count, path_length (number of cells) and search_time.
    """
    open_mask, start, end = prepare_search(maze_matrix, start_point, end_point)

    def heuristic(node):
        return abs(node[0] - end[0]) + abs(node[1] - end[1])

    t0 = time.perf_counter()
    h_start = heuristic(start)
    heap = [(h_start, h_start, 0, start)]
    counter = 0
    best_g = {start: 0}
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
        g = best_g[node]
        for nb in open_neighbors(open_mask, node[0], node[1]):
            if nb in closed:
                continue
            new_g = g + 1
            if new_g < best_g.get(nb, float("inf")):
                best_g[nb] = new_g
                parents[nb] = node
                counter += 1
                h = heuristic(nb)
                heapq.heappush(heap, (new_g + h, h, counter, nb))
    elapsed = time.perf_counter() - t0

    path = reconstruct_path(parents, end) if found else []
    return build_result(found, path, explored, elapsed)
