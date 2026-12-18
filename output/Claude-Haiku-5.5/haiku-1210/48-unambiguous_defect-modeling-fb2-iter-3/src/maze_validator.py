"""Maze structure and layout validation."""

import numpy as np

from config import PATH_VALUE
from utils.grid_utils import bfs_distances, is_connected, normalize_point, open_cell_count


class MazeValidator:
    """Validates maze matrices and optional start/end coordinates.

    Attributes:
        strict_mode: When True, disconnected mazes are errors; otherwise they are warnings.
    """

    def __init__(self, strict_mode=True):
        self.strict_mode = bool(strict_mode)

    @staticmethod
    def check_structure(maze_matrix):
        """Return a list of structural error messages (empty when structure is valid)."""
        if maze_matrix is None:
            return ["maze matrix is None (empty input)"]
        try:
            arr = np.asarray(maze_matrix)
        except (ValueError, TypeError) as exc:
            return [f"maze matrix is malformed (non-numeric or ragged data): {exc}"]
        if arr.size == 0:
            return ["maze matrix is empty (contains no elements)"]
        if arr.ndim != 2:
            return [f"maze matrix must be a 2D array (2 dimensions), got {arr.ndim}D"]
        if arr.dtype.kind not in "biuf":
            return [f"maze matrix contains non-numeric values (dtype {arr.dtype}); "
                    f"incorrect data type"]
        invalid = int(np.count_nonzero(~np.isin(arr, (0, 1))))
        if invalid:
            return [f"invalid maze values: {invalid} element(s) are not 0 (path) or 1 (wall)"]
        return []

    def validate(self, maze_matrix, start_point=None, end_point=None):
        """Validate a maze and optional coordinates.

        The maze must be a 2D integer matrix (uint8 expected) with values 0 and 1.

        Returns:
            dict: valid (bool), is_valid (bool), errors (list[str]),
                  error_messages (list[str], same content as errors),
                  warnings (list[str]).
        """
        def result(errs, warns):
            ok = not errs
            return {"valid": ok, "is_valid": ok, "errors": errs,
                    "error_messages": list(errs), "warnings": warns}

        errors = self.check_structure(maze_matrix)
        warnings = []
        if errors:
            return result(errors, warnings)

        arr = np.asarray(maze_matrix)
        if arr.dtype.kind == "f":
            return result([f"incorrect data type: maze matrix must have an integer dtype "
                           f"(uint8 expected), got {arr.dtype}"], warnings)

        maze = arr.astype(np.uint8)
        open_count = open_cell_count(maze)
        if open_count == 0:
            errors.append("maze has no open path cells")
        elif not is_connected(maze):
            first = np.argwhere(maze == PATH_VALUE)[0]
            dist = bfs_distances(maze, (int(first[0]), int(first[1])))
            unreachable = open_count - int(np.count_nonzero((dist >= 0) & (maze == PATH_VALUE)))
            message = (
                f"maze is disconnected: {unreachable} of {open_count} open cells cannot be "
                f"reached from open cell {[int(first[0]), int(first[1])]}"
            )
            if self.strict_mode:
                errors.append(message)
            else:
                warnings.append(message)

        points = {}
        for name, pt in (("start_point", start_point), ("end_point", end_point)):
            if pt is None:
                continue
            try:
                p = normalize_point(pt, name)
            except (TypeError, ValueError) as exc:
                errors.append(str(exc))
                continue
            if not (0 <= p[0] < maze.shape[0] and 0 <= p[1] < maze.shape[1]):
                errors.append(f"{name} {p} is out of bounds for maze shape {maze.shape}")
                continue
            if maze[p[0], p[1]] != PATH_VALUE:
                errors.append(f"{name} {p} is a wall cell")
                continue
            points[name] = p

        if len(points) == 2 and open_count > 0:
            dist = bfs_distances(maze, tuple(points["start_point"]))
            e = points["end_point"]
            if dist[e[0], e[1]] < 0:
                errors.append(
                    f"end_point {e} is not reachable from start_point {points['start_point']}"
                )

        return result(errors, warnings)
