"""Maze format and reachability validation."""

import numpy as np

from algorithms.common import bfs_distances, normalize_point
from config import PATH_VALUE, WALL_VALUE


class MazeValidator:
    """Validates maze matrices and optional start/end points."""

    def validate(self, maze_matrix, start_point=None, end_point=None):
        """Validate a maze.

        Checks performed:
          * matrix is present and not empty
          * matrix is 2-dimensional
          * dtype is integer or boolean
          * values are only 0 (path) or 1 (wall)
          * start/end (if given) are in bounds, on paths, and reachable from each other

        Returns:
            dict with keys: valid (bool), errors (list[str]), message (str).
        """
        errors = []
        arr = self._to_array(maze_matrix, errors)

        if arr is not None:
            if arr.size == 0:
                errors.append("maze matrix is empty")
            elif arr.ndim != 2:
                errors.append(f"incorrect shape {arr.shape}: maze matrix must be 2-dimensional")
            if arr.dtype != np.bool_ and not np.issubdtype(arr.dtype, np.integer):
                errors.append(f"incorrect data type {arr.dtype}: expected an integer dtype such as uint8")
            elif arr.size > 0:
                invalid = sorted({v.item() for v in np.unique(arr)
                                  if v not in (PATH_VALUE, WALL_VALUE)})
                if invalid:
                    errors.append(f"matrix contains invalid values {invalid}; only 0 and 1 are allowed")

        if arr is not None and not errors and (start_point is not None or end_point is not None):
            self._check_endpoints(arr, start_point, end_point, errors)

        valid = not errors
        message = "maze is valid" if valid else "; ".join(errors)
        return {"valid": valid, "errors": errors, "message": message}

    @staticmethod
    def _to_array(maze_matrix, errors):
        if maze_matrix is None:
            errors.append("maze matrix is None")
            return None
        if isinstance(maze_matrix, np.ndarray):
            return maze_matrix
        try:
            return np.asarray(maze_matrix)
        except (ValueError, TypeError) as exc:
            errors.append(f"maze matrix could not be converted to an array: {exc}")
            return None

    @staticmethod
    def _check_endpoints(arr, start_point, end_point, errors):
        points = {}
        for name, value in (("start_point", start_point), ("end_point", end_point)):
            if value is None:
                continue
            try:
                point = normalize_point(value, arr.shape, name)
            except (TypeError, ValueError) as exc:
                errors.append(str(exc))
                continue
            if arr[point] != PATH_VALUE:
                errors.append(f"{name} [{point[0]}, {point[1]}] is a wall")
            else:
                points[name] = point

        if "start_point" in points and "end_point" in points:
            dist = bfs_distances(arr.astype(np.uint8), points["start_point"])
            end = points["end_point"]
            if dist[end] < 0:
                errors.append(
                    f"end_point [{end[0]}, {end[1]}] is not reachable from start_point "
                    f"[{points['start_point'][0]}, {points['start_point'][1]}]"
                )
