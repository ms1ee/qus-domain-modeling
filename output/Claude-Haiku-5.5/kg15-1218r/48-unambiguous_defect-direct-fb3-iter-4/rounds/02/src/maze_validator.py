"""Maze matrix validation: format, bounds, walls and connectivity."""

import numpy as np

from algorithms.common import check_maze_array, flood_fill, normalize_point
from config import PATH, WALL


class MazeValidator:
    """Validates maze matrices and optional start/end points."""

    def check_format(self, maze_matrix):
        """Check the basic matrix format.

        Returns:
            (grid, errors) where grid is a uint8 numpy array or None, and errors
            is a list of error strings.
        """
        grid, error = check_maze_array(maze_matrix)
        if error is not None:
            return None, [error]
        return grid, []

    def validate(self, maze_matrix, start_point=None, end_point=None):
        """Validate a maze matrix and optional start/end points.

        Returns:
            dict with:
                valid (bool), errors (list[str]), error (first error or None),
                message (all errors joined, or None), error_message (same as message),
                shape, open_cells, wall_cells, connected.
        """
        errors = []
        info = {"shape": None, "open_cells": 0, "wall_cells": 0, "connected": False}
        try:
            grid, errors = self.check_format(maze_matrix)
            if grid is not None:
                info["shape"] = [int(grid.shape[0]), int(grid.shape[1])]
                info["open_cells"] = int(np.sum(grid == PATH))
                info["wall_cells"] = int(np.sum(grid == WALL))

                for name, point in (("start_point", start_point), ("end_point", end_point)):
                    if point is None:
                        continue
                    try:
                        p = normalize_point(point, grid.shape, name)
                    except ValueError as exc:
                        errors.append(str(exc))
                        continue
                    if grid[p] == WALL:
                        errors.append(f"{name} {list(p)} is a wall")

                if info["open_cells"] == 0:
                    errors.append("maze contains no open cells (path cells)")
                else:
                    cells = grid.tolist()
                    first_open = tuple(int(x) for x in np.argwhere(grid == PATH)[0])
                    reached = flood_fill(cells, first_open)
                    connected = len(reached) == info["open_cells"]
                    info["connected"] = connected
                    if not connected:
                        errors.append(
                            f"maze is disconnected: only {len(reached)} of {info['open_cells']} "
                            f"open cells are reachable from {list(first_open)}"
                        )
        except Exception as exc:  # noqa: BLE001 - validator must never crash
            errors.append(f"unexpected validation error: {exc}")

        message = "; ".join(errors) if errors else None
        return {
            "valid": not errors,
            "errors": errors,
            "error": errors[0] if errors else None,
            "message": message,
            "error_message": message,
            **info,
        }
