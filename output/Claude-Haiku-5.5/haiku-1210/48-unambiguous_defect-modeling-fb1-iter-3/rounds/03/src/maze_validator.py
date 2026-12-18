"""Maze format and connectivity validation."""
from __future__ import annotations

from typing import Any, Dict, List, Optional

import numpy as np

from utils.grid_utils import (
    OPEN,
    bfs_distances,
    check_point_in_maze,
    count_open_components,
)


class MazeValidator:
    """Checks maze matrices for format errors and optional connectivity."""

    def __init__(self, check_connectivity: bool = True) -> None:
        self.check_connectivity = bool(check_connectivity)

    @staticmethod
    def _result(errors: List[str]) -> Dict[str, Any]:
        """Build the validation result.

        Keys:
            valid / is_valid: bool validation status.
            errors / error_messages: list of error descriptions.
            message: human-readable summary.
            success: same as valid.
        """
        valid = not errors
        return {
            "valid": valid,
            "is_valid": valid,
            "success": valid,
            "errors": list(errors),
            "error_messages": list(errors),
            "message": "maze is valid" if valid else "; ".join(errors),
        }

    def validate(
        self,
        maze_matrix: Any,
        start_point: Optional[Any] = None,
        end_point: Optional[Any] = None,
    ) -> Dict[str, Any]:
        """Validate a maze matrix and optional endpoints.

        Returns:
            dict with valid (bool), errors (list[str]) and message (str),
            plus the aliases is_valid, error_messages and success.
        """
        try:
            maze = np.asarray(maze_matrix)
        except Exception as exc:
            return self._result([f"maze matrix cannot be converted to an array: {exc}"])
        if maze.size == 0:
            return self._result(["maze matrix is empty"])
        if maze.ndim != 2:
            return self._result([f"maze matrix must be 2-dimensional, got {maze.ndim} dimension(s)"])
        if maze.dtype.kind not in "biuf":
            return self._result([f"maze matrix contains non-numeric data (dtype {maze.dtype})"])
        invalid_count = int(np.count_nonzero(~((maze == 0) | (maze == 1))))
        if invalid_count:
            return self._result(
                [f"maze matrix contains {invalid_count} value(s) other than 0 (path) and 1 (wall)"]
            )

        binary = maze.astype(np.uint8)
        errors: List[str] = []
        start = None
        end = None
        if start_point is not None:
            try:
                start = check_point_in_maze(binary, start_point, "start_point")
                if binary[start] != OPEN:
                    errors.append(f"start_point {list(start)} lies on a wall")
                    start = None
            except (TypeError, ValueError) as exc:
                errors.append(str(exc))
        if end_point is not None:
            try:
                end = check_point_in_maze(binary, end_point, "end_point")
                if binary[end] != OPEN:
                    errors.append(f"end_point {list(end)} lies on a wall")
                    end = None
            except (TypeError, ValueError) as exc:
                errors.append(str(exc))

        open_count = int(np.count_nonzero(binary == OPEN))
        if open_count == 0:
            errors.append("maze has no open (path) cells")
        elif self.check_connectivity and not errors:
            if start is not None and end is not None:
                if end not in bfs_distances(binary, start):
                    errors.append(
                        f"end_point {list(end)} is not reachable from start_point {list(start)}; maze is disconnected"
                    )
            else:
                components = count_open_components(binary)
                if components > 1:
                    errors.append(
                        f"maze is disconnected: open cells form {components} separate regions"
                    )
        return self._result(errors)
