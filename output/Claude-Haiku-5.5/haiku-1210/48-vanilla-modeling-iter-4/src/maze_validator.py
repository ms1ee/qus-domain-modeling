"""Maze format, endpoint and connectivity validation."""
from __future__ import annotations

from typing import Any, Dict, List, Optional

import numpy as np

from algorithms.common import (
    check_point_on_path,
    count_open_regions,
    normalize_point,
    reachable_cells,
)
from config import PATH_VALUE, WALL_VALUE


class MazeValidator:
    """Validate maze matrices and optional start/end points."""

    def check_format(self, maze_matrix: Any) -> List[str]:
        """Return a list of format error messages (empty if the format is valid)."""
        if not isinstance(maze_matrix, np.ndarray):
            return [
                f"maze_matrix must be a numpy.ndarray, got {type(maze_matrix).__name__}"
            ]
        if maze_matrix.size == 0:
            return ["maze_matrix is empty"]
        if maze_matrix.ndim != 2:
            return [
                f"maze_matrix must be 2-D, got shape {maze_matrix.shape} "
                f"({maze_matrix.ndim}-D)"
            ]
        if not np.issubdtype(maze_matrix.dtype, np.integer):
            return [
                f"maze_matrix has invalid data type {maze_matrix.dtype}; "
                "expected an integer type (uint8)"
            ]
        invalid = np.unique(maze_matrix[(maze_matrix != PATH_VALUE) & (maze_matrix != WALL_VALUE)])
        if invalid.size:
            preview = [int(v) for v in invalid[:5]]
            return [f"maze_matrix contains values other than 0 and 1: {preview}"]
        return []

    def validate(
        self,
        maze_matrix: Any,
        start_point: Optional[List[int]] = None,
        end_point: Optional[List[int]] = None,
    ) -> Dict[str, Any]:
        """Validate a maze.

        Returns:
            dict with keys: valid (bool), success (bool), error_messages (list of
            str), connected (bool or None), reachable (bool or None),
            start_point and end_point (normalized or None).
        """
        errors = self.check_format(maze_matrix)
        result: Dict[str, Any] = {
            "valid": False,
            "success": False,
            "error_messages": errors,
            "connected": None,
            "reachable": None,
            "start_point": None,
            "end_point": None,
        }
        if errors:
            return result

        maze = maze_matrix
        if not np.any(maze == PATH_VALUE):
            errors.append("maze contains no open path cells")
            return result

        regions = count_open_regions(maze)
        result["connected"] = regions == 1
        if regions > 1:
            errors.append(
                f"maze is not connected: found {regions} separate open regions"
            )

        start: Optional[List[int]] = None
        end: Optional[List[int]] = None
        if start_point is not None:
            try:
                start = check_point_on_path(maze, start_point, "start_point")
                result["start_point"] = start
            except (TypeError, ValueError) as exc:
                errors.append(str(exc))
        if end_point is not None:
            try:
                end = check_point_on_path(maze, end_point, "end_point")
                result["end_point"] = end
            except (TypeError, ValueError) as exc:
                errors.append(str(exc))

        if start is not None and end is not None:
            reachable = end[0:2] and tuple(end) in reachable_cells(maze, start)
            result["reachable"] = bool(reachable)
            if not reachable:
                errors.append(
                    f"end point {end} is not reachable from start point {start}"
                )

        result["valid"] = not errors
        result["success"] = not errors
        return result
