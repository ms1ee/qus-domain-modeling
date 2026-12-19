"""Maze validation: format, value range, bounds, connectivity."""

import numpy as np

from algorithms.common import bfs_reachable, count_regions, in_bounds, to_coordinate
from config import PASSABLE, WALL


def _is_integer_like(dtype):
    """Maze matrices must hold integer (or boolean) values, not floats or text."""
    return np.issubdtype(dtype, np.bool_) or np.issubdtype(dtype, np.integer)


class MazeValidator:
    """Checks maze matrices and optional start/end points."""

    def validate(self, maze_matrix, start_point=None, end_point=None):
        """Validate a maze.

        Args:
            maze_matrix: Candidate maze (array-like, expected 2D with integer values 0/1).
            start_point: Optional ``[row, column]`` to check.
            end_point: Optional ``[row, column]`` to check.

        Returns:
            dict: valid (bool), errors (list of str), message (str),
            shape, open_cells, region_count.
        """
        errors = []
        info = {"shape": None, "open_cells": 0, "region_count": 0}
        grid = None

        if maze_matrix is None:
            errors.append("maze matrix is None; expected a 2D numpy.ndarray")
        else:
            try:
                grid = np.asarray(maze_matrix)
            except Exception as exc:  # noqa: BLE001
                errors.append(f"maze matrix cannot be converted to an array: {exc}")

        if grid is not None:
            if grid.size == 0:
                errors.append("maze matrix is empty")
            elif grid.ndim != 2:
                errors.append(f"maze matrix must be 2-dimensional, got {grid.ndim} dimension(s)")
            elif not _is_integer_like(grid.dtype):
                errors.append(
                    f"maze matrix has incorrect data type {grid.dtype}; "
                    "expected integer values 0 (path) and 1 (wall)"
                )
            else:
                info["shape"] = list(grid.shape)
                invalid = ~np.isin(grid, [PASSABLE, WALL])
                if np.any(invalid):
                    errors.append(
                        "maze matrix contains invalid values (only 0 and 1 allowed), "
                        f"e.g. {grid[invalid][:5].tolist()}"
                    )
                else:
                    passable = grid == PASSABLE
                    open_cells = int(np.count_nonzero(passable))
                    info["open_cells"] = open_cells
                    if open_cells == 0:
                        errors.append("maze has no passable cells (no 0 values)")
                    else:
                        regions = count_regions(passable)
                        info["region_count"] = regions
                        if regions > 1:
                            errors.append(
                                f"maze is disconnected: found {regions} separate open regions"
                            )
                    coords = {}
                    for label, point in (("start", start_point), ("end", end_point)):
                        if point is None:
                            continue
                        try:
                            coord = to_coordinate(point)
                        except (TypeError, ValueError) as exc:
                            errors.append(f"invalid {label} point: {exc}")
                            continue
                        if not in_bounds(grid.shape, coord):
                            errors.append(
                                f"{label} point {list(coord)} is out of bounds for shape {grid.shape}"
                            )
                        elif not passable[coord]:
                            errors.append(f"{label} point {list(coord)} is a wall")
                        else:
                            coords[label] = coord
                    if "start" in coords and "end" in coords and open_cells > 0:
                        if not bfs_reachable(passable, coords["start"], coords["end"]):
                            errors.append(
                                f"no path exists from start {list(coords['start'])} "
                                f"to end {list(coords['end'])}"
                            )

        return {
            "valid": not errors,
            "errors": errors,
            "message": "OK" if not errors else "; ".join(errors),
            "shape": info["shape"],
            "open_cells": info["open_cells"],
            "region_count": info["region_count"],
        }
