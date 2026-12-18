"""A* pathfinding with a Manhattan-distance heuristic."""

import heapq
import time

from grid_utils import neighbors, reconstruct_path


def heuristic(node, goal):
    """Manhattan distance, admissible and consistent on 4-connected grids."""
    return abs(node[0] - goal[0]) + abs(node[1] - goal[1])


def solve(maze_matrix, start_point, end_point):
    """Find an optimal path using A* search.

    Ties in f are broken in favour of larger g (nodes closer to the goal),
    which keeps the expansion focused and reduces explored nodes.

    Returns dict: found_solution, path ([[r, c], ...] start to end),
    explored_nodes_count, path_length (cells in path), search_time (seconds).
    """
    started = time.perf_counter()
    start = tuple(start_point)
    end = tuple(end_point)
    best_cost = {start: 0}
    parents = {start: None}
    closed = set()
    counter = 0
    # Heap entries: (f, -g, counter, node). Negated g prefers deeper nodes on ties.
    heap = [(heuristic(start, end), 0, counter, start)]
    explored = 0
    found = False
    while heap:
        _, neg_cost, _, node = heapq.heappop(heap)
        cost = -neg_cost
        if node in closed or cost > best_cost[node]:
            continue
        closed.add(node)
        explored += 1
        if node == end:
            found = True
            break
        for nxt in neighbors(maze_matrix, node):
            if nxt in closed:
                continue
            new_cost = cost + 1
            if new_cost < best_cost.get(nxt, float("inf")):
                best_cost[nxt] = new_cost
                parents[nxt] = node
                counter += 1
                heapq.heappush(
                    heap,
                    (new_cost + heuristic(nxt, end), -new_cost, counter, nxt),
                )
    path = reconstruct_path(parents, end) if found else []
    elapsed = time.perf_counter() - started
    return {
        "found_solution": bool(found),
        "path": path,
        "explored_nodes_count": int(explored),
        "path_length": len(path),
        "search_time": float(elapsed),
    }
