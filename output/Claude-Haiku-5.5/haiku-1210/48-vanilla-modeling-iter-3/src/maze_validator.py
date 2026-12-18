"""Maze format and solvability validation."""

from typing import Any, Dict, List, Optional

import numpy as np

from algorithms.common import count_components, flood_fill, validate_point


class MazeValidator:
    """Checks maze matrix format, start/end validity, reachability and connectivity."""

    def __init__(self) -> None:
        self.check_connectivity = True

    def check_format(self, maze_matrix: Any) -> List[str]:
        """Return a list of format error descriptions (empty if format is valid)."""
        errors: List[str] = []
        if not isinstance(maze_matrix, np.ndarray):
            errors.append(f"maze_matrix must be a numpy.ndarray, got {type(maze_matrix).__name__}")
            return errors
        if maze_matrix.size == 0:
            errors.append("maze_matrix is empty")
            return errors
        if maze_matrix.ndim != 2:
            errors.append(f"maze_matrix must be 2-dimensional, got shape {maze_matrix.shape}")
        if maze_matrix.dtype != np.uint8:
            errors.append(f"maze_matrix must have dtype uint8, got {maze_matrix.dtype}")
        if maze_matrix.dtype.kind in "biuf":
            invalid = int(np.count_nonzero(~((maze_matrix == 0) | (maze_matrix == 1))))
            if invalid:
                errors.append(f"maze_matrix contains {invalid} value(s) other than 0 and 1")
        else:
            errors.append(f"maze_matrix has non-numeric data type {maze_matrix.dtype}")
        return errors

    def validate(self, maze_matrix: Any, start_point: Any = None, end_point: Any = None) -> Dict[str, Any]:
        """Validate a maze. Returns dict with keys: valid, errors, error_messages,
        components, reachable, shape."""
        errors = self.check_format(maze_matrix)
        result: Dict[str, Any] = {
            "valid": False,
            "errors": errors,
            "error_messages": errors,
            "components": 0,
            "reachable": None,
            "shape": None,
        }
        if errors:
            return result

        result["shape"] = [int(x) for x in maze_matrix.shape]
        rows, cols = maze_matrix.shape
        open_grid = maze_matrix == 0
        if not open_grid.any():
            errors.append("maze has no open (path) cells")
            return result

        start: Optional[tuple] = None
        end: Optional[tuple] = None
        if start_point is not None:
            try:
                start = validate_point(start_point, rows, cols, "start_point")
                if not open_grid[start]:
                    errors.append("start_point lies on a wall")
                    start = None
            except (TypeError, ValueError) as exc:
                errors.append(str(exc))
        if end_point is not None:
            try:
                end = validate_point(end_point, rows, cols, "end_point")
                if not open_grid[end]:
                    errors.append("end_point lies on a wall")
                    end = None
            except (TypeError, ValueError) as exc:
                errors.append(str(exc))

        if self.check_connectivity:
            components = count_components(maze_matrix)
            result["components"] = components
            if components > 1:
                errors.append(f"maze is not connected: found {components} separate open regions")

        if start is not None and end is not None:
            reachable = bool(flood_fill(open_grid, start)[end])
            result["reachable"] = reachable
            if not reachable:
                errors.append("end_point is not reachable from start_point")

        result["valid"] = len(errors) == 0
        return result
