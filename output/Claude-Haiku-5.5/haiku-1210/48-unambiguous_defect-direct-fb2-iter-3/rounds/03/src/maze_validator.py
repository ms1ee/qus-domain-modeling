"""Maze validation: format checks, endpoint checks and connectivity checks."""

from typing import Any, Dict, List, Optional, Tuple

import numpy as np

from algorithms.grid_utils import bfs_distances, count_components, normalize_point
from config import PATH, WALL


class MazeValidator:
    """Validate maze matrices and optional start/end coordinates."""

    @staticmethod
    def check_matrix(maze_matrix) -> Tuple[Optional[np.ndarray], List[str]]:
        """Check the structural format of a maze matrix.

        Accepts any object convertible to a 2-D numeric array. Used internally
        by generators and solvers.

        Args:
            maze_matrix: Any object convertible to a 2-D numeric array.

        Returns:
            Tuple (uint8 ndarray or None, list of error messages). The array
            is None whenever errors are present.
        """
        if maze_matrix is None:
            return None, ["format error: maze matrix must not be None"]
        if isinstance(maze_matrix, (str, bytes, dict)):
            return None, [
                "format error: maze matrix must be a numpy array or nested list "
                f"(non-numeric input), got {type(maze_matrix).__name__}"
            ]
        try:
            arr = np.asarray(maze_matrix)
        except Exception as exc:
            return None, [f"format error: maze matrix could not be converted to an array "
                          f"(irregular or invalid structure): {exc}"]
        if arr.size == 0:
            return None, ["format error: maze matrix is empty"]
        if arr.dtype.kind not in "biuf":
            return None, [
                f"format error: maze matrix contains non-numeric data (dtype {arr.dtype}); "
                "values must be numeric"
            ]
        if arr.ndim != 2:
            return None, [
                f"format error: maze matrix must be 2D (2-dimensional), got {arr.ndim} dimensions"
            ]
        if not np.all((arr == PATH) | (arr == WALL)):
            return None, [
                "format error: maze matrix may only contain 0 (path) and 1 (wall); "
                "other values are invalid"
            ]
        return arr.astype(np.uint8), []

    @staticmethod
    def _strict_type_errors(maze_matrix) -> List[str]:
        """Enforce the data-format contract: numpy.ndarray with integer dtype."""
        if not isinstance(maze_matrix, np.ndarray):
            return [
                "incorrect data type: maze matrix must be a numpy.ndarray, "
                f"got {type(maze_matrix).__name__}"
            ]
        if maze_matrix.dtype.kind == "f":
            return [
                f"incorrect data type: maze matrix must have an integer dtype (uint8), "
                f"got {maze_matrix.dtype}"
            ]
        return []

    def validate(self, maze_matrix, start_point=None, end_point=None) -> Dict[str, Any]:
        """Validate a maze and optionally its start and end points.

        Checks performed:
            * data type (numpy.ndarray with integer dtype)
            * matrix format (non-empty, 2-D, numeric, values 0/1)
            * at least one open cell
            * all open cells form one connected region
            * start/end (if given) are in bounds and open
            * end is reachable from start (if both given)

        Args:
            maze_matrix: Maze matrix to validate.
            start_point: Optional [row, column] start coordinate.
            end_point: Optional [row, column] end coordinate.

        Returns:
            Dict with success (bool, same as valid), valid (bool), errors
            (list of str), error_message (str), error (str), message (str)
            and shape.
        """
        type_errors = self._strict_type_errors(maze_matrix)
        if type_errors:
            return self._build(type_errors, None)

        maze, errors = self.check_matrix(maze_matrix)
        if errors:
            return self._build(errors, None)

        height, width = maze.shape
        if not np.any(maze == PATH):
            errors.append("maze contains no open (path) cells")
        else:
            regions = count_components(maze)
            if regions > 1:
                errors.append(f"maze is disconnected: found {regions} separate open regions")

        start = None
        end = None
        if start_point is not None:
            try:
                start = normalize_point(start_point, (height, width))
            except ValueError as exc:
                errors.append(f"start_point: {exc}")
            else:
                if int(maze[start[0], start[1]]) == WALL:
                    errors.append(f"start_point {start} is a wall")
                    start = None
        if end_point is not None:
            try:
                end = normalize_point(end_point, (height, width))
            except ValueError as exc:
                errors.append(f"end_point: {exc}")
            else:
                if int(maze[end[0], end[1]]) == WALL:
                    errors.append(f"end_point {end} is a wall")
                    end = None

        if start is not None and end is not None:
            dist = bfs_distances(maze.tolist(), start)
            if dist[end[0], end[1]] < 0:
                errors.append(f"end_point {end} is not reachable from start_point {start}")

        return self._build(errors, (height, width))

    @staticmethod
    def _build(errors: List[str], shape) -> Dict[str, Any]:
        """Assemble the validation result dictionary."""
        message = "; ".join(errors)
        return {
            "success": len(errors) == 0,
            "valid": len(errors) == 0,
            "errors": list(errors),
            "error_message": message,
            "error": message,
            "message": message if errors else "maze is valid",
            "shape": list(shape) if shape is not None else None,
        }
