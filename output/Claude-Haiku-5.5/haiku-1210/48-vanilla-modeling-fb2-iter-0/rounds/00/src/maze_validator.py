"""Maze format and connectivity validation."""

import numpy as np

from algorithms.common import bfs_distance_map, count_open_components, normalize_point


class MazeValidator:
    """Validates maze matrices, endpoints, connectivity and reachability."""

    @staticmethod
    def _result(errors):
        return {
            "valid": len(errors) == 0,
            "errors": list(errors),
            "error_messages": list(errors),
        }

    def validate(self, maze_matrix, start_point=None, end_point=None):
        """Validate a maze matrix and optional endpoints.

        Returns:
            dict with keys valid (bool), errors (list[str]) and error_messages.
        """
        if maze_matrix is None:
            return self._result(["maze_matrix must not be None"])
        if not isinstance(maze_matrix, np.ndarray):
            return self._result(
                [f"maze_matrix must be a numpy.ndarray, got {type(maze_matrix).__name__}"]
            )
        if maze_matrix.size == 0:
            return self._result(["maze_matrix is empty"])
        if maze_matrix.ndim != 2:
            return self._result(
                [
                    f"maze_matrix has incorrect shape {maze_matrix.shape}: "
                    f"expected 2 dimensions, got {maze_matrix.ndim}"
                ]
            )
        if not (np.issubdtype(maze_matrix.dtype, np.number) or maze_matrix.dtype == np.bool_):
            return self._result(
                [f"maze_matrix has incorrect data type {maze_matrix.dtype}: must be numeric"]
            )

        errors = []
        if maze_matrix.dtype != np.uint8:
            errors.append(f"maze_matrix has incorrect data type {maze_matrix.dtype}: must be uint8")

        invalid_mask = ~np.isin(maze_matrix, [0, 1])
        if invalid_mask.any():
            bad = np.unique(maze_matrix[invalid_mask])
            errors.append(
                f"maze_matrix contains values other than 0 and 1: {bad[:5].tolist()}"
            )
            return self._result(errors)

        arr = maze_matrix.astype(np.int64)
        rows, cols = arr.shape
        points = {}
        for name, pt in (("start_point", start_point), ("end_point", end_point)):
            if pt is None:
                continue
            try:
                p = normalize_point(pt, name)
            except (TypeError, ValueError) as exc:
                errors.append(str(exc))
                continue
            if not (0 <= p[0] < rows and 0 <= p[1] < cols):
                errors.append(f"{name} {p} is out of bounds for maze shape {arr.shape}")
                continue
            if arr[p[0], p[1]] != 0:
                errors.append(f"{name} {p} is a wall, not a path cell")
                continue
            points[name] = (p[0], p[1])

        open_count = int(np.count_nonzero(arr == 0))
        if open_count == 0:
            errors.append("maze has no open path cells")
        else:
            components = count_open_components(arr)
            if components > 1:
                errors.append(
                    f"maze is not connected: found {components} separate open regions"
                )

        if "start_point" in points and "end_point" in points:
            dist = bfs_distance_map(arr, points["start_point"])
            end = points["end_point"]
            if dist[end] < 0:
                errors.append(
                    f"end_point {list(end)} is not reachable from start_point "
                    f"{list(points['start_point'])}"
                )

        return self._result(errors)
