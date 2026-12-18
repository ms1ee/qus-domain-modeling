"""Maze format, coordinate and connectivity validation utilities."""
from collections import deque

import numpy as np

DIRECTIONS = ((-1, 0), (1, 0), (0, -1), (0, 1))


def is_integer(value):
    """Return True for Python or numpy integers (booleans excluded)."""
    return isinstance(value, (int, np.integer)) and not isinstance(value, (bool, np.bool_))


def check_matrix_format(maze_matrix):
    """Check that a maze matrix is a non-empty 2D numeric array with values 0/1.

    Returns:
        list of error message strings (empty when valid).
    """
    if maze_matrix is None:
        return ["maze matrix is None"]
    if not isinstance(maze_matrix, np.ndarray):
        return [f"maze matrix must be a numpy.ndarray, got {type(maze_matrix).__name__}"]
    if maze_matrix.size == 0:
        return ["maze matrix is empty"]
    if maze_matrix.ndim != 2:
        return [f"maze matrix must be 2-dimensional, got {maze_matrix.ndim} dimensions"]
    if maze_matrix.dtype.kind not in "biuf":
        return [f"maze matrix must be numeric (0/1), got non-numeric dtype {maze_matrix.dtype}"]
    if not np.isin(maze_matrix, (0, 1)).all():
        return ["maze matrix values must be only 0 (open) or 1 (wall)"]
    return []


def check_point(maze_matrix, point, name="point"):
    """Validate a [row, column] coordinate against a maze matrix.

    Returns:
        (coordinate_list_or_None, error_message_or_None)
    """
    if point is None:
        return None, f"{name} must not be None"
    if isinstance(point, (str, bytes, dict)):
        return None, f"{name} must be a [row, column] pair"
    try:
        seq = list(point)
    except TypeError:
        return None, f"{name} must be a [row, column] pair"
    if len(seq) != 2:
        return None, f"{name} must contain exactly two values [row, column], got {len(seq)}"
    if not all(is_integer(v) for v in seq):
        return None, f"{name} must contain integer coordinates, got {seq}"
    r, c = int(seq[0]), int(seq[1])
    rows, cols = maze_matrix.shape
    if not (0 <= r < rows and 0 <= c < cols):
        return None, f"{name} {[r, c]} is out of bounds for maze of shape {rows}x{cols}"
    if maze_matrix[r, c] != 0:
        return None, f"{name} {[r, c]} is a wall (value 1)"
    return [r, c], None


def bfs_distances(maze, start):
    """Return a dict mapping every open cell reachable from ``start`` to its BFS distance.

    ``start`` must be a tuple of Python ints pointing at an open cell.
    """
    rows, cols = maze.shape
    dist = {start: 0}
    queue = deque([start])
    while queue:
        r, c = queue.popleft()
        for dr, dc in DIRECTIONS:
            nr, nc = r + dr, c + dc
            if 0 <= nr < rows and 0 <= nc < cols and maze[nr, nc] == 0:
                nb = (nr, nc)
                if nb not in dist:
                    dist[nb] = dist[(r, c)] + 1
                    queue.append(nb)
    return dist


def reachable_cells(maze, start):
    """Return the set of open cells reachable from ``start``."""
    return set(bfs_distances(maze, (int(start[0]), int(start[1]))).keys())


def count_components(maze):
    """Return the number of connected regions of open cells."""
    seen = set()
    count = 0
    for r, c in np.argwhere(maze == 0):
        node = (int(r), int(c))
        if node in seen:
            continue
        count += 1
        seen.update(bfs_distances(maze, node).keys())
    return count


class MazeValidator:
    """Validates maze matrices, start/end points and connectivity."""

    def validate(self, maze_matrix, start_point=None, end_point=None):
        """Validate a maze.

        Returns:
            dict with ``valid`` (bool) and ``error_messages`` (list[str]).
        """
        errors = check_matrix_format(maze_matrix)
        if errors:
            return self._result(errors)

        start = end = None
        if start_point is not None:
            start, err = check_point(maze_matrix, start_point, "start_point")
            if err:
                errors.append(err)
        if end_point is not None:
            end, err = check_point(maze_matrix, end_point, "end_point")
            if err:
                errors.append(err)
        if errors:
            return self._result(errors)

        if not np.any(maze_matrix == 0):
            return self._result(["maze has no open cells"])

        if start is not None and end is not None:
            if tuple(end) not in bfs_distances(maze_matrix, tuple(start)):
                errors.append(
                    f"maze is disconnected: no path connects start_point {start} and end_point {end}"
                )
        elif start is not None:
            reached = reachable_cells(maze_matrix, start)
            total = int(np.count_nonzero(maze_matrix == 0))
            if len(reached) != total:
                errors.append(
                    f"maze is disconnected: {total - len(reached)} open cells are unreachable from start_point"
                )
        else:
            comps = count_components(maze_matrix)
            if comps > 1:
                errors.append(f"maze is disconnected: found {comps} separate open regions")
        return self._result(errors)

    @staticmethod
    def _result(errors):
        return {"valid": not errors, "error_messages": list(errors)}
