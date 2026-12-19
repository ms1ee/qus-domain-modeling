"""Maze format validation.

Output convention: 1 = path, 0 = wall.
"""

import numpy as np

from algorithms.bfs_solver import bfs_solve
from algorithms.common import OPEN_VALUE, WALL_VALUE, check_in_bounds, normalize_point


class MazeValidator:
    """Check maze format, optional endpoints and start-to-end reachability."""

    def validate(self, maze_matrix, start_point=None, end_point=None):
        """Validate a maze.

        Checks performed:
            * matrix present, non-empty, 2-dimensional
            * integer data type
            * values only 1 (path) and 0 (wall)
            * optional start/end: valid coordinates, inside bounds, on a path
            * optional start/end: reachable from start to end

        Returns a dict with: valid (bool), errors (list of str),
        error_message (str, empty when valid).
        """
        errors = []
        array = None

        if maze_matrix is None:
            errors.append("maze_matrix is None; a 2-D numpy.ndarray is required")
        elif not isinstance(maze_matrix, (np.ndarray, list)):
            errors.append(
                f"maze_matrix must be a numpy.ndarray or list, got {type(maze_matrix).__name__}"
            )
        else:
            try:
                array = maze_matrix if isinstance(maze_matrix, np.ndarray) else np.asarray(maze_matrix)
            except (ValueError, TypeError) as exc:
                errors.append(f"maze_matrix cannot be converted to an array: {exc}")

        structure_ok = False
        values_ok = False
        if array is not None:
            if array.size == 0:
                errors.append("maze_matrix is empty")
            elif array.ndim != 2:
                errors.append(f"incorrect shape {array.shape}: maze_matrix must be 2-dimensional")
            else:
                structure_ok = True

            if not np.issubdtype(array.dtype, np.integer):
                errors.append(
                    f"incorrect data type {array.dtype}: maze_matrix must contain integers "
                    "(e.g. uint8 or int32)"
                )
            elif array.size > 0:
                invalid = array[(array != OPEN_VALUE) & (array != WALL_VALUE)]
                if invalid.size:
                    errors.append(
                        f"maze_matrix contains {invalid.size} value(s) other than 0 and 1 "
                        f"(e.g. {invalid.flat[0].item()})"
                    )
                else:
                    values_ok = True

        parsed = {}
        if structure_ok:
            for name, point in (("start_point", start_point), ("end_point", end_point)):
                if point is None:
                    continue
                try:
                    coord = normalize_point(point, name)
                    check_in_bounds(coord, array.shape, name)
                except (TypeError, ValueError) as exc:
                    errors.append(str(exc))
                    continue
                if values_ok and array[coord] != OPEN_VALUE:
                    errors.append(f"{name} {list(coord)} is a wall (value 0), not a path cell")
                    continue
                parsed[name] = coord

        if (
            values_ok
            and structure_ok
            and not errors
            and "start_point" in parsed
            and "end_point" in parsed
        ):
            try:
                solution = bfs_solve(array, parsed["start_point"], parsed["end_point"])
                if not solution["found_solution"]:
                    errors.append(
                        f"no path exists from start {list(parsed['start_point'])} to end "
                        f"{list(parsed['end_point'])}: maze is not connected"
                    )
            except (TypeError, ValueError) as exc:
                errors.append(f"reachability check failed: {exc}")

        return {
            "valid": not errors,
            "errors": errors,
            "error_message": "; ".join(errors),
        }
