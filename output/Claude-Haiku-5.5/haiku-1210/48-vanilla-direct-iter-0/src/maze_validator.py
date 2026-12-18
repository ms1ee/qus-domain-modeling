"""Maze format and connectivity validation."""

import numpy as np

from algorithms.common import (
    count_path_components,
    flood_fill,
    normalize_point,
    open_cell_list,
)


class MazeValidator:
    """Validate maze matrices and their start/end connectivity."""

    def validate(self, maze_matrix, start_point=None, end_point=None):
        """Validate a maze matrix.

        Checks type, shape, dtype (uint8), value range (0 and 1 only), the
        number of connected path regions, and, when both endpoints are given,
        that end is reachable from start.

        Returns a dict with:
            valid (bool), errors (list[str]), message (str),
            is_connected (bool), reachable (bool or None), info (dict).
        """
        errors = []
        info = {}

        if not isinstance(maze_matrix, np.ndarray):
            errors.append(
                f"maze_matrix must be a numpy.ndarray, got {type(maze_matrix).__name__}"
            )
            return self._build_result(errors, info, None, None)

        info["shape"] = list(maze_matrix.shape)
        info["dtype"] = str(maze_matrix.dtype)

        if maze_matrix.size == 0:
            errors.append("maze_matrix is empty")
            return self._build_result(errors, info, None, None)
        if maze_matrix.ndim != 2:
            errors.append(
                f"incorrect shape {list(maze_matrix.shape)}: maze_matrix must be 2-dimensional"
            )
            return self._build_result(errors, info, None, None)

        if maze_matrix.dtype != np.uint8:
            errors.append(f"incorrect data type {maze_matrix.dtype}: maze_matrix must be uint8")

        if maze_matrix.dtype.kind in "biuf":
            invalid = [v.item() for v in np.unique(maze_matrix) if v not in (0, 1)]
            if invalid:
                errors.append(
                    f"matrix contains values other than 0 and 1: {invalid[:10]}"
                )
                return self._build_result(errors, info, None, None)
        else:
            errors.append(f"matrix contains non-numeric data (dtype {maze_matrix.dtype})")
            return self._build_result(errors, info, None, None)

        open_cells = open_cell_list(maze_matrix)
        components = count_path_components(maze_matrix)
        info["path_regions"] = components
        if components == 0:
            errors.append("maze has no path cells (value 0)")
        elif components > 1:
            errors.append(f"maze is disconnected: found {components} separate path regions")

        shape = maze_matrix.shape
        start = end = None
        if start_point is not None:
            try:
                start = normalize_point(start_point, shape, "start_point")
            except (TypeError, ValueError) as exc:
                errors.append(str(exc))
            else:
                if maze_matrix[start] == 1:
                    errors.append("start_point is located on a wall")
                    start = None
        if end_point is not None:
            try:
                end = normalize_point(end_point, shape, "end_point")
            except (TypeError, ValueError) as exc:
                errors.append(str(exc))
            else:
                if maze_matrix[end] == 1:
                    errors.append("end_point is located on a wall")
                    end = None

        reachable = None
        if start is not None and end is not None:
            reachable = end in flood_fill(open_cells, start)
            if not reachable:
                errors.append(
                    f"end_point {list(end)} is not reachable from start_point {list(start)}"
                )

        is_connected = components == 1
        return self._build_result(errors, info, is_connected, reachable)

    @staticmethod
    def _build_result(errors, info, is_connected, reachable):
        """Assemble the validation result dictionary."""
        return {
            "valid": len(errors) == 0,
            "errors": list(errors),
            "message": "; ".join(errors) if errors else "Maze is valid",
            "is_connected": bool(is_connected) if is_connected is not None else False,
            "reachable": reachable,
            "info": info,
        }
