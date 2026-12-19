"""Shared helpers used by the generation and solving algorithms."""

import numpy as np

from config import PATH, WALL
from maze_validator import DIRECTIONS, bfs_distances, parse_point, to_maze_array


def cell_indices(length):
    """Return matrix indices of the cell centres along one axis.

    Cells sit at odd indices strictly inside the border, so a matrix of
    length n holds (n - 1) // 2 cells per axis.
    """
    return list(range(1, length - 1, 2))


def prepare_search(maze_matrix, start_point, end_point):
    """Validate a maze and endpoints for a search.

    Returns:
        tuple: (maze uint8 array, start tuple, end tuple)

    Raises:
        ValueError: On invalid maze, malformed points, out-of-bounds or wall endpoints.
    """
    maze = to_maze_array(maze_matrix)
    start = parse_point(start_point, "start_point")
    end = parse_point(end_point, "end_point")
    rows, cols = maze.shape
    for node, name in ((start, "start_point"), (end, "end_point")):
        if not (0 <= node[0] < rows and 0 <= node[1] < cols):
            raise ValueError(f"{name} {list(node)} is out of bounds for maze of shape {rows}x{cols}")
        if maze[node[0], node[1]] == WALL:
            raise ValueError(f"{name} {list(node)} is a wall")
    return maze, start, end


def open_neighbors(maze, node):
    """Yield the open 4-neighbours of a node."""
    rows, cols = maze.shape
    r, c = node
    for dr, dc in DIRECTIONS:
        nr, nc = r + dr, c + dc
        if 0 <= nr < rows and 0 <= nc < cols and maze[nr, nc] == PATH:
            yield (nr, nc)


def build_path(parents, start, end):
    """Reconstruct a start->end path as a list of [row, column] lists."""
    path = []
    node = end
    while node is not None:
        path.append([node[0], node[1]])
        node = parents[node]
    path.reverse()
    return path


def make_result(found, path, explored, elapsed):
    """Build the standard search result dictionary."""
    return {
        "found_solution": bool(found),
        "path": path,
        "explored_nodes_count": int(explored),
        "path_length": len(path),
        "search_time": float(elapsed),
    }


def default_endpoints(maze):
    """Pick a default start (first open cell) and end (farthest reachable cell)."""
    open_positions = np.argwhere(maze == PATH)
    if len(open_positions) == 0:
        raise ValueError("maze contains no open cells")
    start = (int(open_positions[0][0]), int(open_positions[0][1]))
    dist = bfs_distances(maze, start)
    end = max(dist, key=lambda node: dist[node])
    return start, end
