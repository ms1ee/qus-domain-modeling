"""Maze validation: format checks, point checks and connectivity checks."""

from algorithms.common import (
    coerce_maze,
    count_open_regions,
    flood_fill,
    normalize_point,
)
from config import OPEN, WALL


class MazeValidator:
    """Validate maze matrices and optional start/end points."""

    def validate(self, maze_matrix, start_point=None, end_point=None):
        """Validate a maze.

        Checks the matrix format (2D, non-empty, numeric, values 0/1),
        optional start/end coordinates (in bounds, not walls), that the maze
        has open cells, that all open cells form a single connected region,
        and that the end point is reachable from the start point.

        Returns:
            dict with keys valid (bool), errors (list[str]),
            error_message (str), message (str) and details (dict).
        """
        errors = []
        details = {
            "shape": None,
            "open_cells": 0,
            "wall_cells": 0,
            "regions": 0,
            "connected": False,
        }

        try:
            grid = coerce_maze(maze_matrix)
        except (TypeError, ValueError) as exc:
            errors.append(str(exc))
            return self._build_result(errors, details)

        details["shape"] = [int(grid.shape[0]), int(grid.shape[1])]
        details["open_cells"] = int((grid == OPEN).sum())
        details["wall_cells"] = int((grid == WALL).sum())

        if details["open_cells"] == 0:
            errors.append("maze contains no open cells")
        else:
            regions = count_open_regions(grid)
            details["regions"] = regions
            details["connected"] = regions == 1
            if regions > 1:
                errors.append(
                    f"maze is disconnected: found {regions} separate open regions"
                )

        start = None
        end = None
        if start_point is not None:
            try:
                start = normalize_point(start_point, grid.shape, "start_point")
                if grid[start] == WALL:
                    errors.append(f"start_point {list(start)} is a wall")
                    start = None
            except (TypeError, ValueError) as exc:
                errors.append(str(exc))
        if end_point is not None:
            try:
                end = normalize_point(end_point, grid.shape, "end_point")
                if grid[end] == WALL:
                    errors.append(f"end_point {list(end)} is a wall")
                    end = None
            except (TypeError, ValueError) as exc:
                errors.append(str(exc))

        if start is not None and end is not None:
            reachable = flood_fill(grid, start)
            if not reachable[end]:
                errors.append(
                    f"no path exists between start_point {list(start)} "
                    f"and end_point {list(end)}"
                )

        return self._build_result(errors, details)

    @staticmethod
    def _build_result(errors, details):
        valid = not errors
        return {
            "valid": valid,
            "errors": list(errors),
            "error_message": "; ".join(errors),
            "message": "Maze is valid" if valid else "Maze validation failed",
            "details": details,
        }
