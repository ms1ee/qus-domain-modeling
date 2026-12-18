"""Breadth-first search pathfinding: guaranteed shortest path on unit-cost grids."""

from collections import deque

from utils.grid_utils import path_neighbors, reconstruct_path


def solve_bfs(maze, start, end):
    """Return the shortest path (end -> start) and search statistics."""
    parent = {start: None}
    queue = deque([start])
    explored = 0
    found = False

    while queue:
        current = queue.popleft()
        explored += 1
        if current == end:
            found = True
            break
        for nb in path_neighbors(maze, current):
            if nb not in parent:
                parent[nb] = current
                queue.append(nb)

    if not found:
        return {"found_solution": False, "path": [], "explored_nodes_count": explored, "path_length": 0}

    path = reconstruct_path(parent, end)
    return {
        "found_solution": True,
        "path": path,
        "explored_nodes_count": explored,
        "path_length": len(path) - 1,
    }
