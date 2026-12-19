"""Maze format and reachability validation."""

from __future__ import annotations

import numpy as np

from algorithms.common import reachable_cells, to_coord


class MazeValidator:
    """Checks maze matrices for format errors and optional start/end reachability.

    strict_mode additionally rejects boolean dtypes.
    """

    def __init__(self, strict_mode: bool = False) -> None:
        self.strict_mode = bool(strict_mode)

    def validate(self, maze_matrix, start_point=None, end_point=None) -> dict:
        """Return {"valid": bool, "error_messages": list[str]}."""
        errors: list[str] = []
        arr = None

        if maze_matrix is None:
            errors.append("Maze matrix is None")
        elif not isinstance(maze_matrix, np.ndarray):
            errors.append(
                f"Maze matrix must be a numpy.ndarray, got {type(maze_matrix).__name__}"
            )
        elif maze_matrix.size == 0:
            errors.append("Maze matrix is empty")
        elif maze_matrix.ndim != 2:
            errors.append(
                f"Maze matrix has incorrect shape {maze_matrix.shape}; expected 2 dimensions"
            )
        else:
            dtype = maze_matrix.dtype
            is_bool = np.issubdtype(dtype, np.bool_)
            if not (np.issubdtype(dtype, np.integer) or is_bool):
                errors.append(f"Maze matrix has non-numeric data type {dtype}")
            elif self.strict_mode and is_bool:
                errors.append("Maze matrix has boolean data type; strict mode requires integers")
            else:
                invalid = ~np.isin(maze_matrix, (0, 1))
                invalid_count = int(np.count_nonzero(invalid))
                if invalid_count:
                    sample = maze_matrix[invalid].ravel()[0]
                    errors.append(
                        f"Maze matrix contains {invalid_count} value(s) other than 0 and 1 "
                        f"(for example {sample})"
                    )
                else:
                    arr = maze_matrix

        if arr is not None:
            start = self._check_point(arr, start_point, "start_point", errors)
            end = self._check_point(arr, end_point, "end_point", errors)
            if start is not None and end is not None:
                if end not in reachable_cells(arr, start):
                    errors.append(
                        f"End point {list(end)} is not reachable from start point "
                        f"{list(start)}; the maze is disconnected"
                    )

        return {"valid": not errors, "error_messages": errors}

    @staticmethod
    def _check_point(arr, point, name, errors):
        if point is None:
            return None
        try:
            r, c = to_coord(point, name)
        except ValueError as exc:
            errors.append(str(exc))
            return None
        rows, cols = arr.shape
        if not (0 <= r < rows and 0 <= c < cols):
            errors.append(f"{name} {[r, c]} is out of bounds for maze of shape {(rows, cols)}")
            return None
        if arr[r, c] != 0:
            errors.append(f"{name} {[r, c]} is a wall; it must be a path cell (value 0)")
            return None
        return (r, c)
