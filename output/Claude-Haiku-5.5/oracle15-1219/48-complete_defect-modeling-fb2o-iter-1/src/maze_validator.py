"""Maze format and endpoint validation."""

import numpy as np

from algorithms.search_common import (
    count_open_components,
    in_bounds,
    normalize_point,
    reachable,
)
from config import ALLOWED_MAZE_VALUES, MAZE_PATH_VALUE


class MazeValidator:
    """Validate maze matrices and optional start/end coordinates.

    Attributes:
        allowed_values: the permitted matrix values (0 = open, 1 = wall).
    """

    def __init__(self):
        self.allowed_values = list(ALLOWED_MAZE_VALUES)

    def validate(self, maze_matrix, start_point=None, end_point=None):
        """Validate a maze and optional endpoints.

        Checks performed:
            * the matrix is a non-empty 2-D numpy.ndarray or list;
            * the dtype is integer or boolean (floats and strings are rejected);
            * every value is 0 (open) or 1 (wall).
        If start/end are given they must be in bounds and open, and when both are
        valid they must be connected.

        Returns:
            dict with ``valid`` (bool), ``errors`` (list of descriptive strings),
            plus the aliases ``is_valid`` and ``error_messages`` and ``maze_shape``.
        """
        errors = []
        maze = None

        if maze_matrix is None:
            errors.append("Maze matrix is None")
        elif not isinstance(maze_matrix, (np.ndarray, list)):
            errors.append(
                "Maze matrix must be a numpy.ndarray or list, "
                f"got {type(maze_matrix).__name__}"
            )
        else:
            try:
                arr = np.array(maze_matrix)
            except (ValueError, TypeError) as exc:
                errors.append(f"Maze matrix is malformed: {exc}")
            else:
                if arr.size == 0:
                    errors.append("Maze matrix is empty")
                elif arr.ndim != 2:
                    errors.append(
                        f"Maze matrix must be 2-dimensional, got {arr.ndim} dimension(s)"
                    )
                elif not (
                    np.issubdtype(arr.dtype, np.integer) or arr.dtype == np.bool_
                ):
                    errors.append(
                        "Maze matrix must contain integer values (0 or 1), "
                        f"got dtype {arr.dtype}"
                    )
                else:
                    invalid = ~np.isin(arr, self.allowed_values)
                    if invalid.any():
                        bad = np.unique(arr[invalid])[:5].tolist()
                        errors.append(
                            "Maze matrix value range error: values must be 0 or 1; "
                            f"invalid values found: {bad}"
                        )
                    else:
                        maze = arr

        matrix_ok = maze is not None
        points = {}
        if matrix_ok:
            for name, raw in (("start_point", start_point), ("end_point", end_point)):
                if raw is None:
                    continue
                try:
                    coord = normalize_point(raw, name)
                except (TypeError, ValueError) as exc:
                    errors.append(str(exc))
                    continue
                if not in_bounds(maze, coord):
                    errors.append(
                        f"{name} {list(coord)} is out of bounds for maze of shape {maze.shape}"
                    )
                elif maze[coord] != MAZE_PATH_VALUE:
                    errors.append(f"{name} {list(coord)} is a wall cell")
                else:
                    points[name] = coord

            if (
                not errors
                and "start_point" in points
                and "end_point" in points
                and not reachable(maze, points["start_point"], points["end_point"])
            ):
                errors.append(
                    "No path exists between start_point and end_point (maze is disconnected)"
                )

        is_valid = not errors
        return {
            "valid": is_valid,
            "is_valid": is_valid,
            "errors": errors,
            "error_messages": errors,
            "maze_shape": list(maze.shape) if maze is not None else None,
        }

    def check_connectivity(self, maze_matrix):
        """Report whether all open cells form a single connected region."""
        check = self.validate(maze_matrix)
        if not check["valid"]:
            return {"success": False, "connected": False, "components": 0,
                    "errors": check["errors"]}
        maze = np.array(maze_matrix).astype(np.uint8)
        components = count_open_components(maze)
        return {
            "success": True,
            "connected": components <= 1,
            "components": components,
            "errors": [],
        }
