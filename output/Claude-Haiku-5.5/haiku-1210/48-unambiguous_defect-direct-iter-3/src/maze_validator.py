"""Maze format and connectivity validation."""

import numpy as np

from algorithms.grid_utils import (
    PATH_VALUE,
    check_in_bounds,
    count_open_components,
    to_coordinate,
    validate_maze_matrix,
)


class MazeValidator:
    """Validates maze matrices and optional start/end points."""

    def validate(self, maze_matrix, start_point=None, end_point=None):
        """Validate a maze.

        Checks performed: numeric 2-D non-empty matrix, only 0/1 values, at
        least one passage, valid and open start/end points (when given), and
        that all passage cells form one connected region.

        Returns:
            dict with valid (bool), errors (list[str]), error_message (str),
            message (str), connected (bool or None) and open_regions (int or None).
        """
        try:
            grid = validate_maze_matrix(maze_matrix)
        except (TypeError, ValueError) as exc:
            return self._build_result([str(exc)], None, None)

        errors = []
        invalid_values = [value for value in np.unique(grid).tolist() if value not in (0, 1)]
        if invalid_values:
            errors.append(
                f"maze_matrix contains invalid values {invalid_values}; only 0 (path) and 1 (wall) are allowed"
            )

        open_cells = int(np.count_nonzero(grid == PATH_VALUE))
        if open_cells == 0:
            errors.append("maze contains no passage cells (all walls)")

        for name, point in (("start_point", start_point), ("end_point", end_point)):
            if point is None:
                continue
            try:
                coord = to_coordinate(point, name)
            except (TypeError, ValueError) as exc:
                errors.append(str(exc))
                continue
            try:
                check_in_bounds(coord, grid.shape, name)
            except ValueError as exc:
                errors.append(str(exc))
                continue
            if not invalid_values and grid[coord] != PATH_VALUE:
                errors.append(f"{name} {list(coord)} is a wall, not a passage cell")

        connected = None
        regions = None
        if not invalid_values and open_cells > 0:
            regions = count_open_components(grid)
            connected = regions == 1
            if not connected:
                errors.append(f"maze is disconnected: found {regions} separate passage regions")

        return self._build_result(errors, connected, regions)

    @staticmethod
    def _build_result(errors, connected, regions):
        return {
            "valid": not errors,
            "errors": errors,
            "error_message": "; ".join(errors),
            "message": "Maze is valid" if not errors else "Maze is invalid",
            "connected": connected,
            "open_regions": regions,
        }
