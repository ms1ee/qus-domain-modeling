"""Maze matrix and endpoint validation."""

import numpy as np

from algorithms.search_utils import (
    count_components,
    parse_point,
    reachable_cells,
)


class MazeValidator:
    """Validates maze matrices, optional endpoints and connectivity."""

    def validate(self, maze_matrix, start_point=None, end_point=None):
        """Validate a maze.

        The maze must be a 2-dimensional, non-empty array (numpy.ndarray, or a
        list/tuple convertible to one) whose elements are all numeric and whose
        values are only 0 (open) or 1 (wall). Endpoints must be in bounds; an
        endpoint on a wall is reported as a warning, and start-to-end
        disconnection is reported as an error.

        Returns a dict with keys:
          valid (bool), success (bool, same as valid), is_valid (bool),
          errors (list[str]), error_messages (list[str]),
          errorMessages (list[str]), warnings (list[str]),
          error (first error message or None).
        """
        errors = []
        warnings = []
        self._check(maze_matrix, start_point, end_point, errors, warnings)
        valid = len(errors) == 0
        return {
            "valid": valid,
            "success": valid,
            "is_valid": valid,
            "errors": errors,
            "error_messages": errors,
            "errorMessages": errors,
            "warnings": warnings,
            "error": errors[0] if errors else None,
        }

    @staticmethod
    def _to_array(maze_matrix):
        """Return (array, error_message). Exactly one of them is None."""
        if maze_matrix is None:
            return None, "Invalid data type: maze matrix is None; expected a 2D numpy.ndarray"
        if not isinstance(maze_matrix, (np.ndarray, list, tuple)):
            return None, (f"Invalid data type {type(maze_matrix).__name__}: maze matrix must be "
                          "a numpy.ndarray")
        try:
            arr = np.asarray(maze_matrix)
        except Exception as exc:
            return None, f"Invalid data type: maze matrix cannot be converted to an array ({exc})"
        if arr.dtype == object:
            try:
                arr = arr.astype(float)
            except (TypeError, ValueError):
                return None, "Invalid data type: maze matrix contains non-numeric values"
        return arr, None

    def _check(self, maze_matrix, start_point, end_point, errors, warnings):
        """Populate errors and warnings for the given inputs."""
        arr, problem = self._to_array(maze_matrix)
        if problem is not None:
            errors.append(problem)
            return
        if arr.size == 0:
            errors.append("Empty maze matrix: the maze contains no elements")
            return
        if arr.ndim != 2:
            errors.append(f"Invalid dimension: maze matrix must be 2-dimensional, got "
                          f"{arr.ndim} dimensions")
            return
        if not (np.issubdtype(arr.dtype, np.number) or np.issubdtype(arr.dtype, np.bool_)):
            errors.append(f"Invalid data type: maze matrix contains non-numeric values "
                          f"(dtype {arr.dtype})")
            return
        invalid = ~np.isin(arr, [0, 1])
        if invalid.any():
            sample = sorted({str(v) for v in arr[invalid][:5].tolist()})
            errors.append(f"Invalid value range: maze matrix values must be 0 or 1; found "
                          f"{int(invalid.sum())} invalid entries (e.g. {', '.join(sample)})")
            return

        walkable = arr == 0
        start = end = None
        if start_point is not None:
            try:
                start = parse_point(start_point, arr.shape, "start")
                if not walkable[start]:
                    warnings.append(f"Start point {list(start)} is a wall")
                    start = None
            except (TypeError, ValueError) as exc:
                errors.append(str(exc))
        if end_point is not None:
            try:
                end = parse_point(end_point, arr.shape, "end")
                if not walkable[end]:
                    warnings.append(f"End point {list(end)} is a wall")
                    end = None
            except (TypeError, ValueError) as exc:
                errors.append(str(exc))

        if start is not None and end is not None and not errors:
            if end not in reachable_cells(walkable, start):
                errors.append(f"No path exists from start {list(start)} to end {list(end)}; "
                              "the maze is disconnected")

        components = count_components(walkable)
        if components == 0:
            warnings.append("Maze contains no open cells")
        elif components > 1:
            warnings.append(f"Maze contains {components} disconnected open regions")
