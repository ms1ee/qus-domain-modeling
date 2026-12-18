"""A* pathfinding with Manhattan heuristic (admissible for unit-cost grids)."""

import heapq
import itertools

from utils.grid_utils import path_neighbors, reconstruct_path


def _manhattan(a, b):
    return abs(a[0] - b[0]) + abs(a[1] - b[1])


def solve_astar(maze, start, end):
    """Return an optimal path (end -> start) and search statistics."""
    counter = itertools.count()
    g_score = {start: 0}
    parent = {start: None}
    open_heap = [(_manhattan(start, end), next(counter), start)]
    closed = set()
    explored = 0
    found = False

    while open_heap:
        _, _, current = heapq.heappop(open_heap)
        if current in closed:
            continue
        closed.add(current)
        explored += 1
        if current == end:
            found = True
            break

        for nb in path_neighbors(maze, current):
            tentative = g_score[current] + 1
            if tentative < g_score.get(nb, float("inf")):
                g_score[nb] = tentative
                parent[nb] = current
                heapq.heappush(open_heap, (tentative + _manhattan(nb, end), next(counter), nb))

    if not found:
        return {"found_solution": False, "path": [], "explored_nodes_count": explored, "path_length": 0}

    path = reconstruct_path(parent, end)
    return {
        "found_solution": True,
        "path": path,
        "explored_nodes_count": explored,
        "path_length": len(path) - 1,
    }
