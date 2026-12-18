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

    def _check(self, maze_matrix, start_point, end_point, errors, warnings):
        """Populate errors and warnings for the given inputs."""
        if maze_matrix is None:
            errors.append("Maze matrix is None; expected a 2D numpy.ndarray")
            return
        if not isinstance(maze_matrix, (np.ndarray, list, tuple)):
            errors.append(f"Maze matrix has incorrect type {type(maze_matrix).__name__}; "
                          "expected numpy.ndarray")
            return
        try:
            arr = np.asarray(maze_matrix)
        except Exception as exc:
            errors.append(f"Maze matrix cannot be converted to an array: {exc}")
            return
        if arr.size == 0:
            errors.append("Maze matrix is empty")
            return
        if arr.ndim != 2:
            errors.append(f"Maze matrix must be 2-dimensional, got {arr.ndim} dimensions")
            return
        if not (np.issubdtype(arr.dtype, np.number) or np.issubdtype(arr.dtype, np.bool_)):
            errors.append(f"Maze matrix contains non-numeric values (dtype {arr.dtype})")
            return
        invalid = ~np.isin(arr, [0, 1])
        if invalid.any():
            sample = sorted({str(v) for v in arr[invalid][:5].tolist()})
            errors.append(f"Maze matrix values must be 0 or 1; found {int(invalid.sum())} "
                          f"invalid entries (e.g. {', '.join(sample)})")
            return

        walkable = arr == 0
        start = end = None
        if start_point is not None:
            try:
                start = parse_point(start_point, arr.shape, "start")
                if not walkable[start]:
                    errors.append(f"Start point {list(start)} is a wall")
            except (TypeError, ValueError) as exc:
                errors.append(str(exc))
        if end_point is not None:
            try:
                end = parse_point(end_point, arr.shape, "end")
                if not walkable[end]:
                    errors.append(f"End point {list(end)} is a wall")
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
