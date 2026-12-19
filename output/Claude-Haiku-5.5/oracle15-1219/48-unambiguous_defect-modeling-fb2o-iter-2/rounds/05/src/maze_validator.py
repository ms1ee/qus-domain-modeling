"""Maze validation: format checks, coordinate checks and connectivity."""
from __future__ import annotations

from typing import Any, Dict, List

import numpy as np

from maze_common import OPEN, coerce_point, count_components, in_bounds


class MazeValidator:
    """Validates maze matrices and optional start/end points."""

    def __init__(self, check_connectivity: bool = True) -> None:
        self.check_connectivity = check_connectivity

    @staticmethod
    def _result(errors: List[str]) -> Dict[str, Any]:
        valid = not errors
        return {
            "valid": valid,
            "errors": list(errors),
            "error_messages": list(errors),
            "message": "maze is valid" if valid else "; ".join(errors),
        }

    def validate(self, maze_matrix: Any, start_point: Any = None, end_point: Any = None) -> Dict[str, Any]:
        """Validate a maze.

        The maze must be a 2-D numpy.ndarray of numeric values containing only 0 and 1.
        Returns dict with: valid (bool), errors (list[str]), error_messages (list[str]), message (str).
        """
        errors: List[str] = []
        if maze_matrix is None:
            errors.append("maze matrix is None")
            return self._result(errors)
        if not isinstance(maze_matrix, np.ndarray):
            errors.append(f"maze matrix must be a numpy.ndarray, got {type(maze_matrix).__name__}")
            return self._result(errors)
        grid = maze_matrix
        if grid.size == 0:
            errors.append("maze matrix is empty")
            return self._result(errors)
        if grid.ndim != 2:
            errors.append(f"maze matrix must be 2-dimensional, got {grid.ndim} dimensions")
            return self._result(errors)
        if grid.dtype.kind not in "biuf":
            errors.append(f"maze matrix must be numeric, got dtype {grid.dtype}")
            return self._result(errors)
        if grid.dtype.kind == "f" and not np.all(np.isfinite(grid)):
            errors.append("maze matrix contains NaN or infinite values")
            return self._result(errors)
        invalid = np.unique(grid[(grid != 0) & (grid != 1)])
        if invalid.size:
            sample = invalid.tolist()[:5]
            errors.append(f"maze matrix contains values other than 0 and 1: {sample}")
            return self._result(errors)

        open_mask = grid == OPEN
        for label, point in (("start_point", start_point), ("end_point", end_point)):
            if point is None:
                continue
            coord = coerce_point(point)
            if coord is None:
                errors.append(f"{label} must be a [row, col] pair of integers, got {point!r}")
            elif not in_bounds(grid.shape, coord):
                errors.append(f"{label} {list(coord)} is out of bounds for maze shape {grid.shape}")
            elif not open_mask[coord]:
                errors.append(f"{label} {list(coord)} is a wall, not an open cell")

        if not open_mask.any():
            errors.append("maze has no open cells")
        elif self.check_connectivity:
            regions = count_components(grid)
            if regions > 1:
                errors.append(f"maze is disconnected: found {regions} separate open regions")
        return self._result(errors)
