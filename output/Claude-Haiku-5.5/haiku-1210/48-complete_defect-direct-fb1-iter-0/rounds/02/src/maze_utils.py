"""Shared helper functions for maze generation, solving and validation."""

from collections import deque

import numpy as np

from config import DEFAULT_START_POINT, DIRECTIONS, PASSAGE, WALL


def to_point(point, name="point"):
    """Convert a coordinate to a [row, col] list of Python ints.

    Raises:
        ValueError: If the coordinate is missing, malformed, or non-integer.
    """
    if point is None:
        raise ValueError(f"{name} must not be None")
    if isinstance(point, np.ndarray):
        point = point.tolist()
    if not isinstance(point, (list, tuple)):
        raise ValueError(
            f"{name} must be a list or tuple [row, col], got {type(point).__name__}"
        )
    if len(point) != 2:
        raise ValueError(
            f"{name} must contain exactly two values [row, col], got {len(point)} values"
        )
    result = []
    for value in point:
        if isinstance(value, bool) or not isinstance(value, (int, np.integer)):
            raise ValueError(f"{name} coordinates must be integers, got {value!r}")
        result.append(int(value))
    return result


def check_point(maze, point, name="point"):
    """Convert a coordinate and verify it lies inside the maze.

    Returns:
        list: [row, col] list of ints.

    Raises:
        ValueError: If the coordinate is malformed or out of bounds.
    """
    pt = to_point(point, name)
    rows, cols = maze.shape
    if not (0 <= pt[0] < rows and 0 <= pt[1] < cols):
        raise ValueError(
            f"{name} {pt} is out of bounds for maze of shape ({rows}, {cols})"
        )
    return pt


def ensure_maze_array(maze_matrix):
    """Verify that the input is a non-empty 2-D numeric matrix containing only 0 and 1.

    Returns:
        numpy.ndarray: The validated matrix (not copied).

    Raises:
        ValueError: With a descriptive message for any invalid input.
    """
    if maze_matrix is None:
        raise ValueError("maze matrix must not be None")
    if isinstance(maze_matrix, (list, tuple)):
        try:
            maze = np.asarray(maze_matrix)
        except (ValueError, TypeError) as exc:
            raise ValueError(f"maze matrix could not be converted to an array: {exc}") from exc
    elif isinstance(maze_matrix, np.ndarray):
        maze = maze_matrix
    else:
        raise ValueError(
            f"maze matrix must be a numpy.ndarray or list, got {type(maze_matrix).__name__}"
        )
    if maze.size == 0:
        raise ValueError("maze matrix is empty")
    if maze.ndim != 2:
        raise ValueError(f"maze matrix must be 2-dimensional, got {maze.ndim} dimensions")
    if maze.dtype.kind not in ("i", "u", "f"):
        raise ValueError(f"maze matrix must contain numeric values, got dtype {maze.dtype}")
    if not np.isin(maze, (PASSAGE, WALL)).all():
        raise ValueError("maze matrix contains values other than 0 (passage) and 1 (wall)")
    return maze


def normalize_size(size):
    """Convert a maze size (int or (rows, cols)) into a pair of positive ints.

    Raises:
        ValueError: If the size is malformed, non-integer, or not positive.
    """
    if isinstance(size, np.ndarray):
        size = size.tolist()
    if isinstance(size, (list, tuple)):
        if len(size) != 2:
            raise ValueError("size must be an integer or a pair (rows, cols)")
        rows, cols = size[0], size[1]
    else:
        rows = cols = size
    for name, value in (("rows", rows), ("cols", cols)):
        if isinstance(value, bool) or not isinstance(value, (int, np.integer)):
            raise ValueError(f"maze size {name} must be an integer, got {value!r}")
        if value <= 0:
            raise ValueError(f"maze size {name} must be positive, got {value}")
    return int(rows), int(cols)


def check_generation_start(shape, start_point):
    """Return the validated generation start point (default [0, 0] when None)."""
    if start_point is None:
        start_point = DEFAULT_START_POINT
    pt = to_point(start_point, "start_point")
    rows, cols = shape
    if not (0 <= pt[0] < rows and 0 <= pt[1] < cols):
        raise ValueError(
            f"start_point {pt} is out of bounds for maze of shape ({rows}, {cols})"
        )
    return pt


def lattice_end_point(shape, start):
    """Return the bottom-right lattice cell, where lattice cells share the start's parity.

    Generators place cells on positions with the same row/column parity as the start,
    so the end point is the last such row and column.
    """
    rows, cols = shape
    row_idx = [r for r in range(rows) if (r - start[0]) % 2 == 0]
    col_idx = [c for c in range(cols) if (c - start[1]) % 2 == 0]
    return [row_idx[-1], col_idx[-1]]


def passable_neighbors(maze, node):
    """Return the 4-connected passable neighbours of a (row, col) tuple."""
    r, c = node
    rows, cols = maze.shape
    result = []
    for dr, dc in DIRECTIONS:
        nr, nc = r + dr, c + dc
        if 0 <= nr < rows and 0 <= nc < cols and maze[nr, nc] == PASSAGE:
            result.append((nr, nc))
    return result


def prepare_search(maze_matrix, start_point, end_point):
    """Validate maze and endpoints for a search.

    Returns:
        tuple: (maze ndarray, start tuple, end tuple)

    Raises:
        ValueError: On any invalid input, including wall endpoints.
    """
    maze = ensure_maze_array(maze_matrix)
    start = check_point(maze, start_point, "start_point")
    end = check_point(maze, end_point, "end_point")
    if maze[start[0], start[1]] != PASSAGE:
        raise ValueError(f"start_point {start} is a wall")
    if maze[end[0], end[1]] != PASSAGE:
        raise ValueError(f"end_point {end} is a wall")
    return maze, (start[0], start[1]), (end[0], end[1])


def make_solver_result(algorithm, found, path, explored, elapsed, error=None):
    """Build the standard result dictionary returned by every solver."""
    return {
        "algorithm": algorithm,
        "found_solution": bool(found),
        "path": path,
        "explored_nodes_count": int(explored),
        "path_length": len(path),
        "search_time": float(elapsed),
        "error": error,
    }


def reconstruct_path(parents, end):
    """Rebuild a [row, col] path list from a parent map ending at `end`."""
    path = []
    node = end
    while node is not None:
        path.append([int(node[0]), int(node[1])])
        node = parents[node]
    path.reverse()
    return path


def flood_fill(maze, start):
    """Return the set of passable cells reachable from start (tuples)."""
    seen = {start}
    queue = deque([start])
    while queue:
        node = queue.popleft()
        for nb in passable_neighbors(maze, node):
            if nb not in seen:
                seen.add(nb)
                queue.append(nb)
    return seen


def count_components(maze):
    """Count separate connected regions formed by passable cells."""
    remaining = {(int(r), int(c)) for r, c in np.argwhere(maze == PASSAGE)}
    count = 0
    while remaining:
        start = next(iter(remaining))
        remaining -= flood_fill(maze, start)
        count += 1
    return count


def reachable(maze, start, end):
    """Return True if end is reachable from start through passable cells."""
    start_t = (int(start[0]), int(start[1]))
    end_t = (int(end[0]), int(end[1]))
    if maze[start_t] != PASSAGE or maze[end_t] != PASSAGE:
        return False
    return end_t in flood_fill(maze, start_t)


def open_cells_count(maze):
    """Return the number of passable cells."""
    return int(np.count_nonzero(maze == PASSAGE))


def default_endpoints(maze):
    """Return the first and last passable cells in row-major order as [row, col] lists.

    Raises:
        ValueError: If the maze has no passable cells.
    """
    open_positions = np.argwhere(maze == PASSAGE)
    if len(open_positions) == 0:
        raise ValueError("maze has no open passages")
    first = open_positions[0]
    last = open_positions[-1]
    return [int(first[0]), int(first[1])], [int(last[0]), int(last[1])]
