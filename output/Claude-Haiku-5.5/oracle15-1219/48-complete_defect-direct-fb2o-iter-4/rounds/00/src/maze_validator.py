"""Maze validation: matrix format, coordinates and connectivity checks."""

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

    def validate(self, maze_matrix, start_point=None, end_point=None):
        """Validate a maze and optional start/end points.

        Returns:
            dict with keys:
                valid (bool), errors (list[str]), message (str),
                connected (bool or None; None when start/end not both given).
        """
        arr, matrix_errors = coerce_maze(maze_matrix)
        if matrix_errors:
            return {
                "valid": False,
                "errors": matrix_errors,
                "message": "; ".join(matrix_errors),
                "connected": None,
            }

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

        return {
            "valid": not errors,
            "errors": errors,
            "message": "Maze is valid" if not errors else "; ".join(errors),
            "connected": connected,
        }
