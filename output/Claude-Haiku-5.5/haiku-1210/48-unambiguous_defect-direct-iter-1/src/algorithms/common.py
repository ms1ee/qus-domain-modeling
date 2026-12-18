"""Shared helper functions for generators, solvers, validators and analysis."""

from collections import deque

import numpy as np

from config import MAX_MAZE_SIZE, MIN_MAZE_SIZE, NEIGHBOR_OFFSETS


def validate_size(size):
    """Validate a maze size and return it as a Python int.

    Raises:
        TypeError: if size is not an integer.
        ValueError: if size is outside the supported range.
    """
    if isinstance(size, bool) or not isinstance(size, (int, np.integer)):
        raise TypeError(f"maze size must be an integer, got {type(size).__name__}")
    size = int(size)
    if size < MIN_MAZE_SIZE:
        raise ValueError(f"maze size must be at least {MIN_MAZE_SIZE}, got {size}")
    if size > MAX_MAZE_SIZE:
        raise ValueError(f"maze size must be at most {MAX_MAZE_SIZE}, got {size}")
    return size


def parse_point(point, name="point"):
    """Convert a [row, col] sequence into a tuple of Python ints.

    Raises:
        ValueError: if point is None.
        TypeError: if point is not a 2-element sequence of integers.
    """
    if point is None:
        raise ValueError(f"{name} must not be None")
    if isinstance(point, np.ndarray):
        point = point.tolist()
    if not isinstance(point, (list, tuple)) or len(point) != 2:
        raise TypeError(f"{name} must be a sequence of two integers [row, col]")
    coords = []
    for value in point:
        if isinstance(value, bool) or not isinstance(value, (int, np.integer)):
            raise TypeError(f"{name} coordinates must be integers, got {value!r}")
        coords.append(int(value))
    return coords[0], coords[1]


def check_in_bounds(point, shape, name="point"):
    """Raise ValueError if point (row, col) is outside a matrix of the given shape."""
    r, c = point
    if not (0 <= r < shape[0] and 0 <= c < shape[1]):
        raise ValueError(
            f"{name} {[r, c]} is out of bounds for a maze of shape {tuple(shape)}"
        )


def resolve_generation_start(start_point, size):
    """Return the generation start cell for a maze of the given size.

    ``None`` means [0, 0]. Cells of generated mazes live on even coordinates,
    so an odd coordinate is snapped down to the nearest cell coordinate.
    """
    start = (0, 0) if start_point is None else parse_point(start_point, "start_point")
    check_in_bounds(start, (size, size), "start_point")
    return start[0] - start[0] % 2, start[1] - start[1] % 2


def to_coordinate_list(path):
    """Convert an iterable of (row, col) into a list of [int, int] lists."""
    return [[int(r), int(c)] for r, c in path]


def normalize_algorithm_name(name):
    """Normalize an algorithm name: strip, lower-case, 'A*' -> 'astar'."""
    if not isinstance(name, str):
        raise TypeError(f"algorithm name must be a string, got {type(name).__name__}")
    return name.strip().lower().replace("*", "star")


def neighbors(node, shape):
    """Yield the in-bounds 4-connected neighbours of node."""
    r, c = node
    for dr, dc in NEIGHBOR_OFFSETS:
        nr, nc = r + dr, c + dc
        if 0 <= nr < shape[0] and 0 <= nc < shape[1]:
            yield (nr, nc)


def bfs_distances(open_mask, start):
    """Return a dict mapping every open cell reachable from start to its distance."""
    shape = open_mask.shape
    dist = {start: 0}
    queue = deque([start])
    while queue:
        node = queue.popleft()
        for nb in neighbors(node, shape):
            if nb not in dist and open_mask[nb]:
                dist[nb] = dist[node] + 1
                queue.append(nb)
    return dist


def find_farthest_cell(open_mask, start):
    """Return the open cell farthest (in steps) from start."""
    dist = bfs_distances(open_mask, start)
    return max(dist, key=dist.get)


def prepare_search(maze_matrix, start_point, end_point):
    """Validate search inputs and return (open_mask, start, end).

    ``open_mask`` is a boolean matrix that is True for path cells (value 0).

    Raises:
        ValueError / TypeError with a descriptive message on invalid input.
    """
    arr = np.asarray(maze_matrix)
    if arr.size == 0:
        raise ValueError("maze matrix is empty")
    if arr.ndim != 2:
        raise ValueError(f"maze matrix must be 2-dimensional, got {arr.ndim} dimensions")
    if arr.dtype.kind not in "biuf":
        raise TypeError(f"maze matrix must be numeric, got dtype {arr.dtype}")
    start = parse_point(start_point, "start_point")
    end = parse_point(end_point, "end_point")
    check_in_bounds(start, arr.shape, "start_point")
    check_in_bounds(end, arr.shape, "end_point")
    return arr == 0, start, end


def reconstruct_path(parent, start, end):
    """Rebuild the path start -> end from a parent dictionary."""
    path = [end]
    cur = end
    while cur != start:
        cur = parent[cur]
        path.append(cur)
    path.reverse()
    return path


def make_search_result(found, path, explored, elapsed):
    """Build the standard solver result dictionary.

    path_length is the number of steps (edges) on the path; 0 if not found.
    """
    if found:
        coords = to_coordinate_list(path)
        length = len(coords) - 1
    else:
        coords, length = [], 0
    return {
        "found_solution": bool(found),
        "path": coords,
        "explored_nodes_count": int(explored),
        "path_length": int(length),
        "search_time": float(elapsed),
    }
