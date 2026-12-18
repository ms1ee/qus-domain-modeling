"""Maze format and connectivity validation."""

import numpy as np

from algorithms.common import PATH, WALL, check_maze, label_components, parse_point


class MazeValidator:
    """Validate maze matrices and optional start/end coordinates."""

    def validate(self, maze_matrix, start_point=None, end_point=None):
        """Validate a maze.

        Checks performed:
          - maze_matrix is a numpy.ndarray (incorrect data types are rejected)
          - matrix is non-empty, 2-D, numeric, rectangular and contains only 0/1
          - matrix dimensions are odd (standard maze lattice format)
          - at least one open cell exists
          - start/end (if given) are in bounds and not walls
          - if both start and end are given, they must lie in the same
            connected open region
          - without start/end, multiple open regions are reported as warnings

        Returns:
            dict with valid (bool), errors (list of str), error (str or None),
            error_message (str or None), warnings (list of str), message (str)
            and statistics (dict).
        """
        if not isinstance(maze_matrix, np.ndarray):
            return self._result(
                [f"maze_matrix must be a numpy.ndarray, got {type(maze_matrix).__name__}"],
                [],
                {},
            )

        ok, msg, grid = check_maze(maze_matrix)
        if not ok:
            return self._result([msg], [], {})

        errors = []
        warnings = []
        rows, cols = grid.shape
        open_cells = int(np.count_nonzero(grid == PATH))
        stats = {
            "shape": [rows, cols],
            "open_cells": open_cells,
            "wall_cells": rows * cols - open_cells,
        }

        if rows % 2 == 0 or cols % 2 == 0:
            errors.append(
                f"maze dimensions must be odd for the standard maze format, got {rows}x{cols}"
            )

        if open_cells == 0:
            errors.append("maze contains no open (path) cells")

        start = end = None
        if start_point is not None:
            ok, msg, start = parse_point(start_point, grid.shape, "start_point")
            if not ok:
                errors.append(msg)
                start = None
            elif grid[start[0], start[1]] == WALL:
                errors.append(f"start_point {list(start)} is a wall")

        if end_point is not None:
            ok, msg, end = parse_point(end_point, grid.shape, "end_point")
            if not ok:
                errors.append(msg)
                end = None
            elif grid[end[0], end[1]] == WALL:
                errors.append(f"end_point {list(end)} is a wall")

        if open_cells > 0:
            labels, regions = label_components(grid)
            stats["connected_regions"] = regions
            if start is not None and end is not None:
                if grid[start[0], start[1]] != WALL and grid[end[0], end[1]] != WALL:
                    if labels[start[0], start[1]] != labels[end[0], end[1]]:
                        errors.append(
                            f"maze is disconnected: start_point {list(start)} cannot "
                            f"reach end_point {list(end)}"
                        )
            if regions > 1:
                warnings.append(f"maze has {regions} separate open regions")

        return self._result(errors, warnings, stats)

    @staticmethod
    def _result(errors, warnings, stats):
        valid = len(errors) == 0
        message = "Maze is valid" if valid else "; ".join(errors)
        first_error = None if valid else errors[0]
        return {
            "valid": valid,
            "errors": errors,
            "error": first_error,
            "error_message": None if valid else message,
            "warnings": warnings,
            "message": message,
            "statistics": stats,
        }
