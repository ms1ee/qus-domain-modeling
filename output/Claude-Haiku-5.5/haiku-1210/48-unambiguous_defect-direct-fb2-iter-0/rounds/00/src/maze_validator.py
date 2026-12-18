"""Maze validation: format checks, endpoint checks and connectivity checks."""

from collections import deque

import numpy as np

from algorithms.common import neighbors, parse_point
from config import PATH


def flood_fill_count(maze, start):
    """Return the number of open cells reachable from ``start``."""
    visited = np.zeros(maze.shape, dtype=bool)
    visited[start] = True
    queue = deque([start])
    count = 0
    while queue:
        node = queue.popleft()
        count += 1
        for nb in neighbors(maze, node[0], node[1]):
            if not visited[nb]:
                visited[nb] = True
                queue.append(nb)
    return count


def is_connected(maze):
    """True if the maze has open cells and all of them form one connected region."""
    maze = np.asarray(maze)
    open_cells = np.argwhere(maze == PATH)
    if len(open_cells) == 0:
        return False
    first = (int(open_cells[0][0]), int(open_cells[0][1]))
    return flood_fill_count(maze, first) == len(open_cells)


class MazeValidator:
    """Validates maze matrices and optional start/end points."""

    def validate_structure(self, maze_matrix, start_point=None, end_point=None):
        """Validate format and endpoints only (no global connectivity check).

        Returns dict with keys: valid (bool), errors (list[str]),
        error_message (str), connected (None).
        """
        errors = []
        maze = self._check_matrix(maze_matrix, errors)
        if maze is not None:
            self._check_endpoints(maze, start_point, end_point, errors)
        return self._report(errors, None)

    def validate(self, maze_matrix, start_point=None, end_point=None):
        """Full validation including connectivity of all open cells.

        Returns dict with keys: valid (bool), errors (list[str]),
        error_message (str), connected (bool or None), message (str).
        """
        errors = []
        connected = None
        maze = self._check_matrix(maze_matrix, errors)
        if maze is not None:
            self._check_endpoints(maze, start_point, end_point, errors)
            open_cells = np.argwhere(maze == PATH)
            if len(open_cells) == 0:
                errors.append("maze contains no open (path) cells")
            else:
                first = (int(open_cells[0][0]), int(open_cells[0][1]))
                reachable = flood_fill_count(maze, first)
                connected = reachable == len(open_cells)
                if not connected:
                    errors.append(
                        f"maze is disconnected: only {reachable} of {len(open_cells)} "
                        f"open cells are reachable from [{first[0]}, {first[1]}]"
                    )
        return self._report(errors, connected)

    @staticmethod
    def _report(errors, connected):
        valid = not errors
        return {
            "valid": valid,
            "errors": list(errors),
            "error_message": "; ".join(errors),
            "connected": connected,
            "message": "maze is valid" if valid else "maze is invalid",
        }

    @staticmethod
    def _check_matrix(maze_matrix, errors):
        """Return a uint8 2-D array if the matrix is valid, else None (errors appended)."""
        if maze_matrix is None:
            errors.append("maze matrix is None")
            return None
        if isinstance(maze_matrix, (str, bytes, dict, set)):
            errors.append(
                f"maze matrix must be a numpy.ndarray or nested list, got {type(maze_matrix).__name__}"
            )
            return None
        try:
            arr = np.asarray(maze_matrix)
        except Exception as exc:
            errors.append(f"maze matrix cannot be converted to an array: {exc}")
            return None
        if arr.dtype == object:
            errors.append("maze matrix contains non-numeric values")
            return None
        if arr.dtype.kind not in "biuf":
            errors.append(f"maze matrix has non-numeric dtype {arr.dtype}")
            return None
        if arr.size == 0:
            errors.append("maze matrix is empty")
            return None
        if arr.ndim != 2:
            errors.append(f"maze matrix must be 2-dimensional, got {arr.ndim} dimensions")
            return None
        if arr.dtype.kind == "f" and not np.all(np.isfinite(arr)):
            errors.append("maze matrix contains NaN or infinite values")
            return None
        invalid = (arr != 0) & (arr != 1)
        if np.any(invalid):
            sample = np.unique(arr[invalid])[:5].tolist()
            errors.append(f"maze values must be 0 (path) or 1 (wall); found invalid values {sample}")
            return None
        return arr.astype(np.uint8)

    @staticmethod
    def _check_endpoints(maze, start_point, end_point, errors):
        for name, point in (("start_point", start_point), ("end_point", end_point)):
            if point is None:
                continue
            try:
                row, col = parse_point(point, maze.shape, name)
            except ValueError as exc:
                errors.append(str(exc))
                continue
            if maze[row, col] != PATH:
                errors.append(f"{name} [{row}, {col}] is a wall")
