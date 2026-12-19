"""Maze validation: matrix format, value range, coordinates and connectivity checks."""

from algorithms.common import coerce_maze, normalize_point, check_in_bounds, reachable_cells


class MazeValidator:
    """Validates maze matrices and optional start/end coordinates."""

    @staticmethod
    def _check_point(point, grid, name):
        """Return (normalized_point, None) or (None, error_message)."""
        try:
            p = normalize_point(point, name)
            check_in_bounds(p, grid.shape, name)
        except (TypeError, ValueError) as exc:
            return None, str(exc)
        if not grid[p]:
            return None, f"{name} {list(p)} is a wall cell"
        return p, None

    @staticmethod
    def _build_result(errors, connected=None):
        valid = not errors
        message = "Maze is valid" if valid else "; ".join(errors)
        return {
            "valid": valid,
            "is_valid": valid,
            "success": valid,
            "errors": list(errors),
            "error": None if valid else message,
            "message": message,
            "connected": connected,
        }

    def validate(self, maze_matrix, start_point=None, end_point=None):
        """Validate a maze and optional start/end points.

        The maze matrix must be a 2-D numeric array whose values are only 0
        (open) or 1 (wall) - i.e. the value range is checked.

        Returns:
            dict with keys:
                valid (bool), success (bool, same as valid), is_valid (bool),
                errors (list[str]), error (str or None, the joined error
                message when invalid), message (str),
                connected (bool or None; None when start/end not both given).
        """
        arr, matrix_errors = coerce_maze(maze_matrix)
        if matrix_errors:
            return self._build_result(
                [f"maze format/value range check failed: {e}" for e in matrix_errors]
            )

        grid = arr == 0
        errors = []
        start = end = None
        if start_point is not None:
            start, err = self._check_point(start_point, grid, "start_point")
            if err:
                errors.append(err)
        if end_point is not None:
            end, err = self._check_point(end_point, grid, "end_point")
            if err:
                errors.append(err)

        connected = None
        if not errors and start is not None and end is not None:
            connected = end in reachable_cells(grid, start)
            if not connected:
                errors.append(
                    f"start {list(start)} and end {list(end)} are not connected by an open path "
                    "(maze is disconnected)"
                )

        return self._build_result(errors, connected)
