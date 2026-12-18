"""Maze format, value, and connectivity validation."""

import numpy as np

from algorithms.common import open_cells_connected, parse_coordinate, reachable_cells


class MazeValidator:
    """Checks maze matrices and optional start/end points."""

    def validate(self, maze_matrix, start_point=None, end_point=None):
        """Validate a maze.

        Returns a dict with keys: valid (bool), error_messages (list of str).
        """
        errors = []

        if maze_matrix is None:
            errors.append("maze matrix is None")
            return self._result(errors)
        if not isinstance(maze_matrix, np.ndarray):
            errors.append(
                f"incorrect data type: expected numpy.ndarray, got {type(maze_matrix).__name__}"
            )
            return self._result(errors)
        if maze_matrix.size == 0:
            errors.append("maze matrix is empty")
            return self._result(errors)
        if maze_matrix.ndim != 2:
            errors.append(
                f"incorrect shape {tuple(maze_matrix.shape)}: expected a 2-dimensional matrix"
            )
            return self._result(errors)

        dtype = maze_matrix.dtype
        numeric = np.issubdtype(dtype, np.integer) or np.issubdtype(dtype, np.floating)
        if not numeric:
            errors.append(f"non-numeric data type {dtype}; expected uint8")
            return self._result(errors)
        if dtype != np.uint8:
            errors.append(f"incorrect data type {dtype}; expected uint8")

        invalid_values = np.setdiff1d(np.unique(maze_matrix), [0, 1])
        if invalid_values.size:
            errors.append(
                f"matrix contains values other than 0 and 1: {invalid_values.tolist()}"
            )
        if errors:
            return self._result(errors)

        grid = maze_matrix.astype(np.uint8)
        if not np.any(grid == 0):
            errors.append("maze has no open cells (value 0)")
            return self._result(errors)
        if not open_cells_connected(grid):
            errors.append("maze is disconnected: open cells form more than one region")

        start = None
        end = None
        if start_point is not None:
            try:
                start = parse_coordinate(start_point, grid.shape, "start_point")
                if grid[start[0], start[1]] != 0:
                    errors.append(f"start point {list(start)} is a wall")
                    start = None
            except ValueError as exc:
                errors.append(str(exc))
        if end_point is not None:
            try:
                end = parse_coordinate(end_point, grid.shape, "end_point")
                if grid[end[0], end[1]] != 0:
                    errors.append(f"end point {list(end)} is a wall")
                    end = None
            except ValueError as exc:
                errors.append(str(exc))
        if start is not None and end is not None:
            if end not in reachable_cells(grid, start):
                errors.append(
                    f"end point {list(end)} is not reachable from start point {list(start)}"
                )

        return self._result(errors)

    @staticmethod
    def _result(errors):
        return {"valid": len(errors) == 0, "error_messages": list(errors)}
