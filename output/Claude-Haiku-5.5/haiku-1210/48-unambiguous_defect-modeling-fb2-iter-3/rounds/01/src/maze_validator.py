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
            return ["maze matrix is None"]
        try:
            arr = np.asarray(maze_matrix)
        except (ValueError, TypeError) as exc:
            return [f"maze matrix cannot be converted to an array: {exc}"]
        errors = []
        if arr.size == 0:
            errors.append("maze matrix is empty")
            return errors
        if arr.ndim != 2:
            errors.append(f"maze matrix must be 2-dimensional, got {arr.ndim} dimensions")
        if arr.dtype.kind not in "biuf":
            errors.append(f"maze matrix must contain numeric values, got dtype {arr.dtype}")
            return errors
        invalid = int(np.count_nonzero(~np.isin(arr, (0, 1))))
        if invalid:
            errors.append(
                f"maze matrix contains {invalid} value(s) other than 0 (path) and 1 (wall)"
            )
        return errors

    def validate(self, maze_matrix, start_point=None, end_point=None):
        """Validate a maze and optional coordinates.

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

        maze = np.asarray(maze_matrix).astype(np.uint8)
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
