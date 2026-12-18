"""Maze format and connectivity validation."""

import numpy as np

from config import PATH_VALUE
from grid_utils import bfs_distances, count_components, in_bounds, to_point


class MazeValidator:
    """Validates maze matrices and start/end points."""

    def check_format(self, maze_matrix):
        """Check the structural format of a maze.

        Returns (maze_uint8_array, errors). On failure the array is None and
        errors contains at least one description.
        """
        if maze_matrix is None:
            return None, ["maze matrix is None"]
        if isinstance(maze_matrix, (str, bytes)):
            return None, ["maze matrix must be a numpy array or nested list, not a string"]
        try:
            arr = np.asarray(maze_matrix)
        except (ValueError, TypeError) as exc:
            return None, [f"maze matrix cannot be converted to an array: {exc}"]
        if arr.size == 0:
            return None, ["maze matrix is empty"]
        if arr.dtype.kind not in "biuf":
            return None, [f"maze matrix contains non-numeric data (dtype {arr.dtype})"]
        if arr.ndim != 2:
            return None, [f"maze matrix must be 2-dimensional, got {arr.ndim} dimensions"]
        if arr.dtype.kind == "f" and not np.all(np.isfinite(arr)):
            return None, ["maze matrix contains NaN or infinite values"]
        unique_values = np.unique(arr).tolist()
        invalid = [v for v in unique_values if v not in (0, 1)]
        if invalid:
            return None, [
                f"maze values must be 0 (path) or 1 (wall), found invalid values {invalid[:5]}"
            ]
        return arr.astype(np.uint8), []

    def check_point(self, maze, point, name="point"):
        """Check a [row, column] point against a maze.

        Returns (point_tuple, None) on success or (None, error_message).
        """
        if maze is None:
            return None, f"{name} cannot be checked without a valid maze"
        try:
            pt = to_point(point, name)
        except ValueError as exc:
            return None, str(exc)
        if not in_bounds(maze, pt):
            return None, (
                f"{name} {list(pt)} is out of bounds for maze shape {tuple(maze.shape)}"
            )
        if maze[pt] != PATH_VALUE:
            return None, f"{name} {list(pt)} is a wall cell"
        return pt, None

    def validate(self, maze_matrix, start_point=None, end_point=None):
        """Validate a maze and optional start/end points.

        Returns a dict with keys: valid (bool), errors (list[str]),
        error_message (str) and details (dict).
        """
        maze, errors = self.check_format(maze_matrix)
        details = {}
        if not errors:
            open_cells = int(np.count_nonzero(maze == PATH_VALUE))
            details = {
                "shape": [int(maze.shape[0]), int(maze.shape[1])],
                "open_cells": open_cells,
                "wall_cells": int(maze.size - open_cells),
            }
            if open_cells == 0:
                errors.append("maze contains no open path cells")
            else:
                regions = count_components(maze)
                details["connected_regions"] = regions
                if regions > 1:
                    errors.append(
                        f"maze is disconnected: found {regions} separate open regions"
                    )
            start = None
            end = None
            if start_point is not None:
                start, err = self.check_point(maze, start_point, "start_point")
                if err:
                    errors.append(err)
            if end_point is not None:
                end, err = self.check_point(maze, end_point, "end_point")
                if err:
                    errors.append(err)
            if start is not None and end is not None:
                distances, _ = bfs_distances(maze, start)
                if end not in distances:
                    errors.append("no path exists between start_point and end_point")
                else:
                    details["shortest_path_cells"] = distances[end] + 1
        return {
            "valid": not errors,
            "errors": list(errors),
            "error_message": "; ".join(errors),
            "details": details,
        }
