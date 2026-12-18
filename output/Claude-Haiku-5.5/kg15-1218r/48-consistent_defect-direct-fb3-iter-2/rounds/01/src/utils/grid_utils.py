"""Shared grid helpers: coordinate parsing, neighbour search and connectivity."""

from collections import deque

import numpy as np

from config import PATH

DIRECTIONS = ((-1, 0), (1, 0), (0, -1), (0, 1))


def parse_int(value, name="value"):
    """Convert an integer-like value to int, rejecting bool and non-integers."""
    if isinstance(value, (bool, np.bool_)):
        raise TypeError(f"{name} must be an integer, got bool")
    if isinstance(value, (int, np.integer)):
        return int(value)
    if isinstance(value, (float, np.floating)) and float(value).is_integer():
        return int(value)
    raise TypeError(f"{name} must be an integer, got {value!r}")


def parse_coordinate(value, name="coordinate"):
    """Parse a [row, col] coordinate into a tuple of Python ints."""
    if value is None or isinstance(value, (str, bytes, dict)):
        raise TypeError(
            f"{name} must be a sequence of two integers [row, col], "
            f"got {type(value).__name__}"
        )
    try:
        items = list(value)
    except TypeError as exc:
        raise TypeError(
            f"{name} must be a sequence of two integers [row, col], "
            f"got {type(value).__name__}"
        ) from exc
    if len(items) != 2:
        raise ValueError(f"{name} must have exactly two elements [row, col], got {len(items)}")
    return (parse_int(items[0], name), parse_int(items[1], name))


def to_list(coord):
    """Convert a coordinate to the canonical [row, col] list of Python ints."""
    return [int(coord[0]), int(coord[1])]


def in_bounds(shape, coord):
    """Return True if coord lies inside a matrix of the given shape."""
    r, c = coord
    return 0 <= r < shape[0] and 0 <= c < shape[1]


def cell_count(length, offset):
    """Number of lattice cells along one axis: indices offset, offset+2, ... < length."""
    if length <= offset:
        return 0
    return (length - offset + 1) // 2


def snap_to_cell(coord, offset, cell_rows, cell_cols):
    """Snap a matrix coordinate to the nearest lattice cell position at or before it."""

    def snap(value, count):
        index = (value - offset) // 2
        index = min(max(index, 0), count - 1)
        return offset + 2 * index

    return (snap(coord[0], cell_rows), snap(coord[1], cell_cols))


def path_neighbors(maze, node):
    """Return passable (value 0) 4-neighbours of node as tuples."""
    r, c = node
    rows, cols = maze.shape
    result = []
    for dr, dc in DIRECTIONS:
        nr, nc = r + dr, c + dc
        if 0 <= nr < rows and 0 <= nc < cols and maze[nr, nc] == PATH:
            result.append((nr, nc))
    return result


def bfs_distances(maze, start):
    """Breadth-first distances from start over passable cells (insertion order = BFS order)."""
    dist = {start: 0}
    queue = deque([start])
    while queue:
        current = queue.popleft()
        for nb in path_neighbors(maze, current):
            if nb not in dist:
                dist[nb] = dist[current] + 1
                queue.append(nb)
    return dist


def farthest_cell(maze, start):
    """Return (node, distance) of the passable cell farthest from start."""
    dist = bfs_distances(maze, start)
    best, best_d = start, 0
    for node, d in dist.items():
        if d >= best_d:
            best, best_d = node, d
    return best, best_d


def count_components(maze):
    """Count connected components of passable cells (4-connectivity)."""
    rows, cols = maze.shape
    seen = np.zeros((rows, cols), dtype=bool)
    count = 0
    for r in range(rows):
        for c in range(cols):
            if maze[r, c] == PATH and not seen[r, c]:
                count += 1
                seen[r, c] = True
                stack = [(r, c)]
                while stack:
                    current = stack.pop()
                    for nb in path_neighbors(maze, current):
                        if not seen[nb]:
                            seen[nb] = True
                            stack.append(nb)
    return count


def reconstruct_path(parent, end):
    """Build the end -> start path from a parent map."""
    path = []
    node = end
    while node is not None:
        path.append(node)
        node = parent[node]
    return path


def check_endpoints(maze, start, end):
    """Raise ValueError if start or end is out of bounds or on a wall."""
    for name, point in (("start", start), ("end", end)):
        if not in_bounds(maze.shape, point):
            raise ValueError(
                f"{name} point {list(point)} is out of bounds for maze shape {maze.shape}"
            )
        if maze[point] != PATH:
            raise ValueError(f"{name} point {list(point)} is a wall (value 1)")
