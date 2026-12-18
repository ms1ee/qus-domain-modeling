"""Maze matrix format and reachability validation."""

import numpy as np

from config import PATH_VALUE, WALL_VALUE
from algorithms._common import normalize_point, open_grid, bfs_distances


class MazeValidator:
    """Validate maze matrices and optional start/end points."""

    def validate(self, maze_matrix, start_point=None, end_point=None):
        """Validate a maze.

        Checks: non-null, convertible to array, non-empty, numeric values,
        integer dtype, 2-D shape, values only 0/1, start/end within bounds and
        on path cells, and reachability of end from start (when both given).

        Returns dict: valid (bool), errors (list[str]), error_message (str or None),
        shape, dtype.
        """
        errors = []
        arr = self._to_array(maze_matrix, errors)
        shape = None
        dtype = None
        if arr is not None:
            shape = list(arr.shape)
            dtype = str(arr.dtype)
            self._check_array(arr, errors)
            if not errors:
                start = self._check_point(start_point, "start_point", arr, errors)
                end = self._check_point(end_point, "end_point", arr, errors)
                if start is not None and end is not None:
                    dist = bfs_distances(open_grid(arr), start)
                    if end not in dist:
                        errors.append(
                            f"end point {[end[0], end[1]]} is not reachable from start point "
                            f"{[start[0], start[1]]}; the maze is disconnected"
                        )
        return {
            "valid": not errors,
            "errors": errors,
            "error_message": "; ".join(errors) if errors else None,
            "shape": shape,
            "dtype": dtype,
        }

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
            errors.append(f"maze matrix cannot be converted to a numeric array: {exc}")
            return None

    @staticmethod
    def _check_array(arr, errors):
        if arr.size == 0:
            errors.append("maze matrix is empty")
            return
        if arr.dtype.kind not in "iufb":
            errors.append(f"maze matrix contains non-numeric values (dtype {arr.dtype})")
            return
        if arr.dtype.kind not in "iu":
            errors.append(
                f"incorrect data type {arr.dtype}; maze matrices must use an integer "
                "dtype such as uint8 or int32"
            )
        if arr.ndim != 2:
            errors.append(f"incorrect shape {arr.shape}; maze matrix must be 2-dimensional")
            return
        invalid = ~np.isin(arr, (PATH_VALUE, WALL_VALUE))
        if invalid.any():
            bad = np.unique(arr[invalid])[:5].tolist()
            errors.append(
                f"maze matrix contains {int(invalid.sum())} value(s) other than 0 and 1 "
                f"(examples: {bad})"
            )

    @staticmethod
    def _check_point(point, name, arr, errors):
        if point is None:
            return None
        try:
            coord = normalize_point(point, arr.shape, name)
        except ValueError as exc:
            errors.append(str(exc))
            return None
        if arr[coord] != PATH_VALUE:
            errors.append(f"{name} {list(coord)} is a wall cell")
            return None
        return coord
