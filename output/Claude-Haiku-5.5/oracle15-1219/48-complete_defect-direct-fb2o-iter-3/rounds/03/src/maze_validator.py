"""Maze format and value-range validation, with connectivity reported separately."""

from typing import Any, Dict, List, Optional

import numpy as np

from algorithms.common import check_maze_matrix, count_regions, flood_fill, validate_point
from config import PATH


class MazeValidator:
    """Validate maze matrices and optional start/end coordinates."""

    def validate(self, maze_matrix: Any, start_point: Optional[Any] = None,
                 end_point: Optional[Any] = None) -> Dict[str, Any]:
        """Validate a maze.

        ``valid`` is False only for format problems: the matrix must be a
        non-empty 2D numeric array (numpy.ndarray, or nested list/tuple that
        converts to one) whose values are only 0 or 1, and any supplied
        start/end must be in-bounds path cells. Connectivity is not a format
        property, so a well-formed but disconnected maze is still ``valid``;
        its connectivity is reported via ``connected``, ``region_count`` and
        ``warnings``.

        Returns:
            Dict with valid (bool), errors (list[str]), warnings (list[str]),
            error_message (str), connected (bool or None) and region_count (int or None).
        """
        if isinstance(maze_matrix, (list, tuple)):
            try:
                converted = np.asarray(maze_matrix)
            except (ValueError, TypeError) as exc:
                return self._result(False, [f"maze_matrix could not be converted to an array: {exc}"],
                                    [], None, None)
            maze_matrix = converted

        error = check_maze_matrix(maze_matrix)
        if error:
            return self._result(False, [error], [], None, None)

        errors: List[str] = []
        warnings: List[str] = []
        open_mask = np.asarray(maze_matrix) == PATH
        start = end = None
        if start_point is not None:
            start, err = validate_point(maze_matrix, start_point, "start_point")
            if err:
                errors.append(err)
        if end_point is not None:
            end, err = validate_point(maze_matrix, end_point, "end_point")
            if err:
                errors.append(err)

        if not open_mask.any():
            warnings.append("maze contains no open (path) cells")
            return self._result(not errors, errors, warnings, False, 0)

        regions = count_regions(open_mask)
        if start is not None and end is not None and not errors:
            connected = end in flood_fill(open_mask, start)
            if not connected:
                warnings.append("end_point is not reachable from start_point (maze is disconnected)")
        else:
            connected = regions <= 1
        if regions > 1:
            warnings.append(f"maze is disconnected: found {regions} separate open regions")

        return self._result(not errors, errors, warnings, connected, regions)

    @staticmethod
    def _result(valid: bool, errors: List[str], warnings: List[str],
                connected: Optional[bool], regions: Optional[int]) -> Dict[str, Any]:
        return {
            "valid": bool(valid),
            "errors": list(errors),
            "warnings": list(warnings),
            "error_message": "; ".join(errors),
            "connected": connected,
            "region_count": regions,
        }
