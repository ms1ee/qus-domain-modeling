"""Maze format and connectivity validation."""

import numpy as np

from algorithms.grid_utils import bfs_distances, count_components, parse_coordinate


class MazeValidator:
    """Validate maze matrices and optional start/end points.

    Attributes:
        expected_dtype: the required numpy dtype (uint8).
    """

    def __init__(self):
        self.expected_dtype = np.dtype(np.uint8)

    def validate(self, maze_matrix, start_point=None, end_point=None):
        """Validate a maze.

        Checks: type convertibility, numeric content, 2-D shape, non-empty,
        uint8 dtype, values only 0/1, start/end in bounds and open, a single
        connected open region, and reachability from start to end.

        Returns:
            dict with keys valid (bool), errors (list of str) and
            error_messages (same list).
        """
        errors = []
        if maze_matrix is None:
            errors.append("maze matrix is None")
            return self._result(errors)

        if isinstance(maze_matrix, np.ndarray):
            arr = maze_matrix
        elif isinstance(maze_matrix, (list, tuple)):
            try:
                arr = np.asarray(maze_matrix)
            except Exception as exc:  # noqa: BLE001
                errors.append(f"maze matrix cannot be converted to an array: {exc}")
                return self._result(errors)
        else:
            errors.append(f"maze matrix must be a numpy.ndarray, got {type(maze_matrix).__name__}")
            return self._result(errors)

        if arr.size == 0:
            errors.append("maze matrix is empty")
            return self._result(errors)
        if arr.dtype.kind not in "biuf":
            errors.append(f"maze matrix contains non-numeric values (dtype {arr.dtype})")
            return self._result(errors)
        if arr.ndim != 2:
            errors.append(f"incorrect shape {arr.shape}: expected a 2-D matrix")
            return self._result(errors)
        if arr.dtype != self.expected_dtype:
            errors.append(f"incorrect data type {arr.dtype}: expected {self.expected_dtype}")
        invalid = ~((arr == 0) | (arr == 1))
        if np.any(invalid):
            bad_values = np.unique(arr[invalid])[:5].tolist()
            errors.append(f"matrix contains values other than 0 and 1: {bad_values}")

        height, width = arr.shape
        mask = arr == 0
        points = {}
        for name, point in (("start_point", start_point), ("end_point", end_point)):
            if point is None:
                continue
            try:
                coord = parse_coordinate(point, name)
            except (TypeError, ValueError) as exc:
                errors.append(str(exc))
                continue
            if not (0 <= coord[0] < height and 0 <= coord[1] < width):
                errors.append(f"{name} {list(coord)} is out of bounds for shape {height}x{width}")
                continue
            if not mask[coord]:
                errors.append(f"{name} {list(coord)} is a wall")
                continue
            points[name] = coord

        if not np.any(mask):
            errors.append("maze has no open path cells")
        else:
            components = count_components(mask)
            if components > 1:
                errors.append(f"maze is disconnected: {components} separate open regions found")

        if "start_point" in points and "end_point" in points:
            start = points["start_point"]
            end = points["end_point"]
            if end not in bfs_distances(mask, start):
                errors.append(
                    f"end point {list(end)} is not reachable from start point {list(start)}"
                )
        return self._result(errors)

    @staticmethod
    def _result(errors):
        return {"valid": not errors, "errors": list(errors), "error_messages": list(errors)}
