"""Maze matrix and endpoint validation."""

import numpy as np

from algorithms.common import count_components, in_bounds, normalize_point, reachable_set


class MazeValidator:
    """Validates maze matrices, endpoints and connectivity.

    Attributes:
        check_connectivity: when True, the open cells must form one region.
    """

    def __init__(self, check_connectivity=True):
        self.check_connectivity = bool(check_connectivity)

    def validate(self, maze_matrix, start_point=None, end_point=None):
        """Validate the maze and optional endpoints.

        Returns dict with valid (bool), is_valid (bool), error_messages (list[str])
        and error (str or None).
        """
        errors = []
        if maze_matrix is None:
            errors.append("maze matrix is None")
        elif not isinstance(maze_matrix, np.ndarray):
            errors.append(
                f"maze matrix must be a numpy.ndarray, got {type(maze_matrix).__name__}"
            )
        elif maze_matrix.size == 0:
            errors.append("maze matrix is empty")
        elif maze_matrix.ndim != 2:
            errors.append(
                f"maze matrix must be 2-dimensional, got {maze_matrix.ndim} dimensions"
            )
        elif maze_matrix.dtype.kind not in "biuf":
            errors.append(
                f"maze matrix contains non-numeric data of dtype {maze_matrix.dtype}"
            )
        else:
            invalid_count = int((~np.isin(maze_matrix, (0, 1))).sum())
            if invalid_count:
                errors.append(
                    f"maze matrix contains {invalid_count} value(s) other than 0 (path) or 1 (wall)"
                )

        if not errors:
            maze = maze_matrix.astype(np.uint8)
            if self.check_connectivity:
                regions = count_components(maze)
                if regions == 0:
                    errors.append("maze has no open cells (no path exists)")
                elif regions > 1:
                    errors.append(
                        f"maze is disconnected: found {regions} separate open regions"
                    )

            start = end = None
            for name, point in (("start_point", start_point), ("end_point", end_point)):
                if point is None:
                    continue
                try:
                    coord = normalize_point(point, name)
                except ValueError as exc:
                    errors.append(str(exc))
                    continue
                if not in_bounds(maze, coord[0], coord[1]):
                    errors.append(
                        f"{name} {coord} is out of bounds for maze shape {maze.shape}"
                    )
                elif maze[coord[0], coord[1]] != 0:
                    errors.append(f"{name} {coord} is a wall")
                elif name == "start_point":
                    start = coord
                else:
                    end = coord

            if start is not None and end is not None:
                if (end[0], end[1]) not in reachable_set(maze, start):
                    errors.append(
                        f"end_point {end} is not reachable from start_point {start}"
                    )

        valid = not errors
        return {
            "valid": valid,
            "is_valid": valid,
            "error_messages": errors,
            "error": "; ".join(errors) if errors else None,
        }
