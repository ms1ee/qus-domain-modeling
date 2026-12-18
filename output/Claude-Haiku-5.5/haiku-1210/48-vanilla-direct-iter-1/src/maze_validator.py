"""Maze format, endpoint and connectivity validation."""

import numpy as np

from utils.grid import bfs_distances, count_open_components, to_point


class MazeValidator:
    """Validate maze matrices and optional start/end points."""

    @staticmethod
    def _result(errors):
        return {
            "valid": not errors,
            "errors": list(errors),
            "message": "Maze is valid" if not errors else "; ".join(errors),
        }

    def validate(self, maze_matrix, start_point=None, end_point=None):
        """Validate a maze.

        Checks: type, emptiness, 2D shape, uint8 dtype, numeric values, values
        restricted to {0, 1}, start/end bounds and openness, connectivity of all
        open cells, and reachability from start to end.

        Returns:
            dict with valid (bool), errors (list of str) and message (str).
        """
        errors = []
        if maze_matrix is None:
            errors.append("maze_matrix is None")
            return self._result(errors)
        if not isinstance(maze_matrix, np.ndarray):
            errors.append(
                f"maze_matrix must be a numpy.ndarray, got {type(maze_matrix).__name__}"
            )
            return self._result(errors)
        if maze_matrix.size == 0:
            errors.append("maze_matrix is empty")
            return self._result(errors)
        if maze_matrix.ndim != 2:
            errors.append(
                f"incorrect shape {maze_matrix.shape}: maze must be 2-dimensional"
            )
            return self._result(errors)
        if maze_matrix.dtype.kind not in "biuf":
            errors.append(
                f"non-numeric data type {maze_matrix.dtype}: maze must contain 0/1 values"
            )
            return self._result(errors)
        if maze_matrix.dtype != np.uint8:
            errors.append(f"incorrect data type {maze_matrix.dtype}: expected uint8")

        bad_values = [v for v in np.unique(maze_matrix).tolist() if v not in (0, 1)]
        if bad_values:
            errors.append(
                f"matrix contains invalid values {bad_values[:5]}; only 0 (path) and 1 (wall) are allowed"
            )
            return self._result(errors)

        binary = maze_matrix.astype(np.uint8)
        open_mask = binary == 0
        if not open_mask.any():
            errors.append("maze has no open path cells")
            return self._result(errors)

        start = None
        end = None
        if start_point is not None:
            try:
                p = to_point(start_point, "start_point")
                if not (0 <= p[0] < binary.shape[0] and 0 <= p[1] < binary.shape[1]):
                    errors.append(f"start_point {list(p)} is out of bounds for shape {binary.shape}")
                elif binary[p] != 0:
                    errors.append(f"start_point {list(p)} is a wall")
                else:
                    start = p
            except ValueError as exc:
                errors.append(str(exc))
        if end_point is not None:
            try:
                p = to_point(end_point, "end_point")
                if not (0 <= p[0] < binary.shape[0] and 0 <= p[1] < binary.shape[1]):
                    errors.append(f"end_point {list(p)} is out of bounds for shape {binary.shape}")
                elif binary[p] != 0:
                    errors.append(f"end_point {list(p)} is a wall")
                else:
                    end = p
            except ValueError as exc:
                errors.append(str(exc))

        components = count_open_components(binary)
        if components > 1:
            errors.append(
                f"maze is disconnected: {components} separate open regions found"
            )

        if start is not None and end is not None:
            distances = bfs_distances(binary, start)
            if distances[end] < 0:
                errors.append(
                    f"end_point {list(end)} is not reachable from start_point {list(start)}"
                )

        return self._result(errors)
