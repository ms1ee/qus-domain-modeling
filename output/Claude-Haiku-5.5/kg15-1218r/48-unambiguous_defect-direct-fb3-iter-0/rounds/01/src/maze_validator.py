"""Maze format and connectivity validation."""

import numpy as np

from algorithms.common import PATH, WALL, check_maze, label_components, parse_point


class MazeValidator:
    """Validate maze matrices and optional start/end coordinates."""

    def validate(self, maze_matrix, start_point=None, end_point=None):
        """Validate a maze.

        Checks performed:
          - matrix is non-empty, 2-D, numeric, rectangular and contains only 0/1
          - at least one open cell exists
          - start/end (if given) are in bounds and not walls
          - all open cells form a single connected region

        Returns:
            dict with valid (bool), errors (list of str), error (str or None),
            error_message (str or None), message (str) and statistics (dict).
        """
        ok, msg, grid = check_maze(maze_matrix)
        if not ok:
            return self._result([msg], {})

        errors = []
        rows, cols = grid.shape
        open_cells = int(np.count_nonzero(grid == PATH))
        stats = {
            "shape": [rows, cols],
            "open_cells": open_cells,
            "wall_cells": rows * cols - open_cells,
        }

        if open_cells == 0:
            errors.append("maze contains no open (path) cells")

        if start_point is not None:
            ok, msg, start = parse_point(start_point, grid.shape, "start_point")
            if not ok:
                errors.append(msg)
            elif grid[start[0], start[1]] == WALL:
                errors.append(f"start_point {list(start)} is a wall")

        if end_point is not None:
            ok, msg, end = parse_point(end_point, grid.shape, "end_point")
            if not ok:
                errors.append(msg)
            elif grid[end[0], end[1]] == WALL:
                errors.append(f"end_point {list(end)} is a wall")

        if open_cells > 0:
            _, regions = label_components(grid)
            stats["connected_regions"] = regions
            if regions > 1:
                errors.append(
                    f"maze is disconnected: found {regions} separate open regions"
                )

        return self._result(errors, stats)

    @staticmethod
    def _result(errors, stats):
        valid = len(errors) == 0
        message = "Maze is valid" if valid else "; ".join(errors)
        first_error = None if valid else errors[0]
        return {
            "valid": valid,
            "errors": errors,
            "error": first_error,
            "error_message": None if valid else message,
            "message": message,
            "statistics": stats,
        }
