"""Maze format and connectivity validation."""

import numpy as np

from utils.grid import bfs_distances, count_components, open_list, to_point


class MazeValidator:
    """Validates maze matrices: dtype, values, shape, connectivity and reachability."""

    def __init__(self):
        self.allowed_values = [0, 1]
        self.required_dtype = "uint8"

    def check_structure(self, maze_matrix):
        """Return a list of structural error messages (empty when well formed)."""
        if maze_matrix is None:
            return ["maze matrix is None"]
        if not isinstance(maze_matrix, np.ndarray):
            return [f"maze matrix must be a numpy.ndarray, got {type(maze_matrix).__name__}"]
        if maze_matrix.size == 0:
            return ["maze matrix is empty"]
        if maze_matrix.ndim != 2:
            return [
                f"maze matrix must be 2-dimensional, got {maze_matrix.ndim} dimensions "
                f"with shape {maze_matrix.shape}"
            ]
        errors = []
        if maze_matrix.dtype != np.dtype(self.required_dtype):
            errors.append(
                f"incorrect data type: expected {self.required_dtype}, got {maze_matrix.dtype}"
            )
        if maze_matrix.dtype.kind not in "biuf":
            errors.append(f"maze matrix contains non-numeric values (dtype {maze_matrix.dtype})")
            return errors
        invalid_mask = ~np.isin(maze_matrix, self.allowed_values)
        if np.any(invalid_mask):
            bad_values = np.unique(maze_matrix[invalid_mask])
            sample = bad_values[:5].tolist()
            errors.append(
                f"matrix contains {int(invalid_mask.sum())} value(s) other than 0 and 1, "
                f"e.g. {sample}"
            )
        return errors

    def validate(self, maze_matrix, start_point=None, end_point=None):
        """Validate a maze and optionally its start and end points.

        Returns a dict with keys: valid (bool), error_messages (list[str]),
        connected (bool or None), reachable (bool or None).
        """
        errors = self.check_structure(maze_matrix)
        connected = None
        reachable = None
        if not errors:
            open_grid = open_list(maze_matrix)
            open_count = sum(sum(1 for value in row if value) for row in open_grid)
            if open_count == 0:
                errors.append("maze has no open (0) cells")
            else:
                components = count_components(open_grid)
                connected = components == 1
                if components > 1:
                    errors.append(
                        f"maze is disconnected: found {components} separate open regions"
                    )

            start = end = None
            shape = maze_matrix.shape
            if start_point is not None:
                try:
                    start = to_point(start_point, shape, "start_point")
                    if not open_grid[start[0]][start[1]]:
                        errors.append(f"start point {list(start)} is a wall")
                        start = None
                except ValueError as exc:
                    errors.append(str(exc))
            if end_point is not None:
                try:
                    end = to_point(end_point, shape, "end_point")
                    if not open_grid[end[0]][end[1]]:
                        errors.append(f"end point {list(end)} is a wall")
                        end = None
                except ValueError as exc:
                    errors.append(str(exc))

            if start is not None and end is not None and open_count > 0:
                reachable = end in bfs_distances(open_grid, start)
                if not reachable:
                    errors.append(
                        f"end point {list(end)} is not reachable from start point {list(start)}"
                    )

        return {
            "valid": len(errors) == 0,
            "error_messages": errors,
            "connected": connected,
            "reachable": reachable,
        }
