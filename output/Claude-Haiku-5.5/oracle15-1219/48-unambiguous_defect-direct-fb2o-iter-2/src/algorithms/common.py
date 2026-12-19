"""Shared helpers for maze generation, solving, validation and analysis.

All coordinates are [row, column]. Maze matrices use 0 for path and 1 for wall.
"""

from collections import deque

import numpy as np

from config import MIN_MAZE_DIMENSION, NEIGHBOR_DIRECTIONS, PATH


class MazeError(ValueError):
    """Raised when maze data, coordinates or parameters are invalid."""


def coerce_maze(maze_matrix):
    """Convert input to a validated uint8 maze matrix.

    Raises:
        MazeError: for None, empty, non-2D, non-numeric, or non 0/1 values.
    """
    if maze_matrix is None:
        raise MazeError("maze_matrix must not be None")
    if isinstance(maze_matrix, (str, bytes)):
        raise MazeError("maze_matrix must be a 2-D numeric array or list, not a string")
    try:
        arr = np.asarray(maze_matrix)
    except Exception as exc:  # numpy may raise various errors for ragged input
        raise MazeError(f"maze_matrix cannot be converted to an array: {exc}") from exc
    if arr.size == 0:
        raise MazeError("maze_matrix is empty")
    if arr.ndim != 2:
        raise MazeError(f"maze_matrix must be 2-dimensional, got {arr.ndim} dimension(s)")
    if arr.dtype == np.bool_:
        arr = arr.astype(np.uint8)
    elif not np.issubdtype(arr.dtype, np.number):
        raise MazeError(f"maze_matrix must contain numeric values, got dtype {arr.dtype}")
    if not np.all((arr == 0) | (arr == 1)):
        raise MazeError("maze_matrix values must be only 0 (path) or 1 (wall)")
    return arr.astype(np.uint8)


def parse_point(point, name="point"):
    """Parse a [row, column] pair into a tuple of Python ints.

    Raises:
        MazeError: if the point is missing, malformed or non-integer.
    """
    if point is None:
        raise MazeError(f"{name} must not be None")
    if isinstance(point, np.ndarray):
        point = point.tolist()
    if not isinstance(point, (list, tuple)) or len(point) != 2:
        raise MazeError(f"{name} must be a [row, column] pair")
    coords = []
    for value in point:
        if isinstance(value, bool) or not isinstance(value, (int, np.integer)):
            raise MazeError(f"{name} coordinates must be integers, got {value!r}")
        coords.append(int(value))
    return (coords[0], coords[1])


def check_point_in_maze(maze, point, name="point"):
    """Ensure a point lies inside the maze and on an open (path) cell.

    Raises:
        MazeError: if out of bounds or on a wall.
    """
    rows, cols = maze.shape
    r, c = point
    if not (0 <= r < rows and 0 <= c < cols):
        raise MazeError(
            f"{name} {[r, c]} is out of bounds for maze of shape {rows}x{cols}"
        )
    if maze[r, c] != PATH:
        raise MazeError(f"{name} {[r, c]} is a wall cell")


def prepare_inputs(maze_matrix, start_point, end_point):
    """Validate maze and both endpoints. Returns (maze, start, end).

    Raises:
        MazeError: on any invalid input.
    """
    maze = coerce_maze(maze_matrix)
    start = parse_point(start_point, "start_point")
    end = parse_point(end_point, "end_point")
    check_point_in_maze(maze, start, "start_point")
    check_point_in_maze(maze, end, "end_point")
    return maze, start, end


def open_neighbors(maze, r, c):
    """Return the 4-connected open (path) neighbours of cell (r, c)."""
    rows, cols = maze.shape
    result = []
    for dr, dc in NEIGHBOR_DIRECTIONS:
        nr, nc = r + dr, c + dc
        if 0 <= nr < rows and 0 <= nc < cols and maze[nr, nc] == PATH:
            result.append((nr, nc))
    return result


def bfs_distances(maze, start):
    """Return a matrix of shortest step distances from start (-1 if unreachable)."""
    rows, cols = maze.shape
    dist = np.full((rows, cols), -1, dtype=np.int64)
    sr, sc = start
    dist[sr, sc] = 0
    queue = deque([(sr, sc)])
    while queue:
        r, c = queue.popleft()
        for nr, nc in open_neighbors(maze, r, c):
            if dist[nr, nc] < 0:
                dist[nr, nc] = dist[r, c] + 1
                queue.append((nr, nc))
    return dist


def count_components(maze):
    """Count 4-connected components of open cells in the maze."""
    rows, cols = maze.shape
    seen = np.zeros((rows, cols), dtype=bool)
    count = 0
    for r in range(rows):
        for c in range(cols):
            if maze[r, c] == PATH and not seen[r, c]:
                count += 1
                seen[r, c] = True
                queue = deque([(r, c)])
                while queue:
                    cr, cc = queue.popleft()
                    for nr, nc in open_neighbors(maze, cr, cc):
                        if not seen[nr, nc]:
                            seen[nr, nc] = True
                            queue.append((nr, nc))
    return count


def farthest_open_cell(maze, start):
    """Return the reachable open cell farthest (in steps) from start."""
    dist = bfs_distances(maze, start)
    flat_index = int(np.argmax(dist))
    r, c = np.unravel_index(flat_index, dist.shape)
    return (int(r), int(c))


def reconstruct_path(parent, end):
    """Rebuild a [row, col] path list from a parent map (parent[start] is None)."""
    path = []
    node = end
    while node is not None:
        path.append([int(node[0]), int(node[1])])
        node = parent[node]
    path.reverse()
    return path


def solver_result(algorithm, found=False, path=None, explored=0, search_time=0.0, error=None):
    """Build the standard result dictionary returned by all solvers."""
    path = list(path) if path else []
    return {
        "success": error is None,
        "algorithm": algorithm,
        "found_solution": bool(found) and error is None,
        "path": path,
        "explored_nodes_count": int(explored),
        "path_length": len(path),
        "search_time": float(search_time),
        "error": error,
    }


def normalize_size(size):
    """Return (rows, cols) odd dimensions for a maze of the requested size.

    Args:
        size: int or (rows, cols). Even values are increased by one so that
            the maze has a wall border and passages on odd indices.

    Raises:
        MazeError: for non-integers, negative or too small sizes.
    """
    if isinstance(size, (list, tuple)):
        if len(size) != 2:
            raise MazeError("size must be an int or a (rows, cols) pair")
        rows, cols = size
    else:
        rows = cols = size
    dims = []
    for name, value in (("rows", rows), ("cols", cols)):
        if isinstance(value, bool) or not isinstance(value, (int, np.integer)):
            raise MazeError(f"maze size {name} must be an integer, got {value!r}")
        if value < 0:
            raise MazeError(f"maze size must not be negative, got {value}")
        if value < MIN_MAZE_DIMENSION:
            raise MazeError(
                f"maze size must be at least {MIN_MAZE_DIMENSION}, got {value}"
            )
        dims.append(int(value) + (1 if int(value) % 2 == 0 else 0))
    return dims[0], dims[1]


def _snap_index(value, dim):
    """Move an index onto an odd (passage) index inside the interior."""
    if value % 2 == 1:
        return value
    if value + 1 <= dim - 2:
        return value + 1
    return value - 1


def snap_to_cell(point, rows, cols):
    """Snap a requested start point onto the nearest passage cell.

    Passage cells have both coordinates odd.

    Raises:
        MazeError: if the point is out of bounds.
    """
    r, c = point
    if not (0 <= r < rows and 0 <= c < cols):
        raise MazeError(
            f"start_point {[r, c]} is out of bounds for maze of shape {rows}x{cols}"
        )
    return (_snap_index(r, rows), _snap_index(c, cols))
