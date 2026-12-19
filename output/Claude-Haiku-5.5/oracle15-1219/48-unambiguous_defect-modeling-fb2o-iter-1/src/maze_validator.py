"""Maze matrix validation: format, values, start/end points and connectivity."""

import numpy as np

from algorithms.base import coerce_point, in_bounds, reachable_cells
from config import PATH_VALUE, WALL_VALUE


class MazeValidator:
    """Validates maze matrices and optional start/end points."""

    def validate(self, maze_matrix, start_point=None, end_point=None):
        """Validate a maze.

        A valid maze is a non-empty, 2-D numpy.ndarray with an integer dtype whose
        values are only 0 (path) or 1 (wall), with in-bounds open start/end points
        (if given) that lie in a single connected open region.

        Returns:
            dict: valid (bool), errors (list[str], empty when valid), message (str).
        """
        errors = []
        grid = self._check_matrix(maze_matrix, errors)
        if grid is None:
            return self._result(errors)

        start = None
        end = None
        if start_point is not None:
            start = self._check_point(start_point, "start_point", grid, errors)
        if end_point is not None:
            end = self._check_point(end_point, "end_point", grid, errors)

        if not errors:
            self._check_connectivity(grid, start, end, errors)
        return self._result(errors)

    @staticmethod
    def _result(errors):
        return {
            "valid": not errors,
            "errors": list(errors),
            "message": "maze is valid" if not errors else "; ".join(errors),
        }

    @staticmethod
    def _check_matrix(maze_matrix, errors):
        if maze_matrix is None:
            errors.append("maze_matrix is None; expected a 2-D numpy.ndarray")
            return None
        if not isinstance(maze_matrix, np.ndarray):
            errors.append(
                f"maze_matrix has invalid type {type(maze_matrix).__name__}; expected a numpy.ndarray"
            )
            return None
        grid = maze_matrix
        if grid.size == 0:
            errors.append("maze_matrix is empty")
            return None
        if grid.dtype == object or grid.dtype.kind in ("U", "S", "V", "M", "m", "c"):
            errors.append(f"maze_matrix contains non-numeric values (dtype {grid.dtype})")
            return None
        if grid.dtype.kind == "b":
            errors.append("maze_matrix has invalid dtype bool; expected an integer array of 0 and 1")
            return None
        if grid.dtype.kind == "f":
            errors.append(f"maze_matrix has invalid dtype {grid.dtype}; expected an integer array of 0 and 1")
            return None
        if grid.dtype.kind not in ("i", "u"):
            errors.append(f"maze_matrix has unsupported dtype {grid.dtype}; expected an integer array")
            return None
        if grid.ndim != 2:
            errors.append(f"maze_matrix must be 2-dimensional, got {grid.ndim} dimensions")
            return None
        invalid_count = int(np.count_nonzero(~np.isin(grid, [PATH_VALUE, WALL_VALUE])))
        if invalid_count:
            errors.append(
                f"maze_matrix contains {invalid_count} value(s) other than 0 (path) and 1 (wall)"
            )
            return None
        return grid

    @staticmethod
    def _check_point(point, name, grid, errors):
        try:
            row, col = coerce_point(point, name)
        except (TypeError, ValueError) as exc:
            errors.append(str(exc))
            return None
        if not in_bounds(grid, row, col):
            errors.append(f"{name} {[row, col]} is out of bounds for maze shape {grid.shape}")
            return None
        if grid[row, col] == WALL_VALUE:
            errors.append(f"{name} {[row, col]} is a wall")
            return None
        return (row, col)

    @staticmethod
    def _check_connectivity(grid, start, end, errors):
        open_cells = np.argwhere(grid == PATH_VALUE)
        total = len(open_cells)
        if total == 0:
            errors.append("maze has no open cells (path values)")
            return
        origin = start if start is not None else (int(open_cells[0][0]), int(open_cells[0][1]))
        reachable = reachable_cells(grid, origin)
        if len(reachable) != total:
            errors.append(
                f"maze is disconnected: only {len(reachable)} of {total} open cells are reachable from {list(origin)}"
            )
        if start is not None and end is not None and end not in reachable:
            errors.append(f"end_point {list(end)} is not reachable from start_point {list(start)}")
