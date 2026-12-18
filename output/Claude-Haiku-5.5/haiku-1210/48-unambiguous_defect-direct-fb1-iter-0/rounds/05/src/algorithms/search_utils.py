"""Shared helpers for the pathfinding algorithms and generators."""

from collections import deque

from config import PATH_VALUE, WALL_VALUE, NEIGHBOR_OFFSETS
from maze_validator import normalize_matrix, normalize_point


def prepare_search_inputs(maze_matrix, start_point, end_point):
    """Validate solver inputs and build a fast search grid.

    Returns:
        (info, None) where info is a dict with keys grid (nested list of
        bools, True = open), shape, start (tuple) and end (tuple); or
        (None, error_message).
    """
    arr, err = normalize_matrix(maze_matrix)
    if err:
        return None, err
    start, err = normalize_point(start_point, arr.shape, "start_point")
    if err:
        return None, err
    end, err = normalize_point(end_point, arr.shape, "end_point")
    if err:
        return None, err
    if arr[start] == WALL_VALUE:
        return None, "start_point is on a wall"
    if arr[end] == WALL_VALUE:
        return None, "end_point is on a wall"
    grid = (arr == PATH_VALUE).tolist()
    return {"grid": grid, "shape": arr.shape, "start": start, "end": end}, None


def open_neighbors(grid, node):
    """Return the open 4-neighbours of ``node`` as (row, col) tuples."""
    rows = len(grid)
    cols = len(grid[0])
    r, c = node
    result = []
    for dr, dc in NEIGHBOR_OFFSETS:
        nr, nc = r + dr, c + dc
        if 0 <= nr < rows and 0 <= nc < cols and grid[nr][nc]:
            result.append((nr, nc))
    return result


def reconstruct_path(parent, start, end):
    """Rebuild the start->end path from a parent map as a list of [row, col]."""
    path = []
    node = end
    while node is not None:
        path.append([node[0], node[1]])
        if node == start:
            break
        node = parent.get(node)
    path.reverse()
    if not path or path[0] != [start[0], start[1]]:
        return []
    return path


def make_result(algorithm, found, path, explored, elapsed, error=None):
    """Build the standard solver result dictionary."""
    return {
        "algorithm": algorithm,
        "found_solution": bool(found),
        "path": path,
        "explored_nodes_count": int(explored),
        "path_length": len(path),
        "search_time": float(elapsed),
        "error": error,
    }


def bfs_order(grid, start):
    """Breadth-first search from ``start``.

    Returns:
        (distance dict, list of reached nodes in BFS order).
    """
    dist = {start: 0}
    order = [start]
    queue = deque([start])
    while queue:
        node = queue.popleft()
        for nb in open_neighbors(grid, node):
            if nb not in dist:
                dist[nb] = dist[node] + 1
                queue.append(nb)
                order.append(nb)
    return dist, order


def farthest_cell(grid, start):
    """Return (node, distance) of the cell farthest from ``start`` by path length."""
    dist, order = bfs_order(grid, start)
    far = order[-1]
    return far, dist[far]
