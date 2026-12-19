"""Maze format and connectivity validation."""

from typing import Any, Dict, List, Optional

import numpy as np

from algorithms.common import check_maze_matrix, count_regions, flood_fill, validate_point
from config import PATH


class MazeValidator:
    """Validate maze matrices and optional start/end coordinates."""

    def validate(self, maze_matrix: Any, start_point: Optional[Any] = None,
                 end_point: Optional[Any] = None) -> Dict[str, Any]:
        """Validate a maze.

        Checks performed:
          - matrix is a non-empty 2D numeric numpy.ndarray with values only 0/1;
          - start/end (if given) are in bounds and are path cells;
          - the maze has open cells and they form one connected region
            (when start and end are given, only their reachability is required).

        Returns:
            Dict with valid (bool), errors (list[str]), error_message (str),
            connected (bool or None) and region_count (int or None).
        """
        error = check_maze_matrix(maze_matrix)
        if error:
            return self._result(False, [error], None, None)

        errors: List[str] = []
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
            errors.append("maze contains no open (path) cells")
            return self._result(False, errors, 0, False)

        regions = count_regions(open_mask)
        connected = regions <= 1
        if start is not None and end is not None:
            connected = end in flood_fill(open_mask, start) if start is not None and not errors else connected
            if not errors and not connected:
                errors.append("end_point is not reachable from start_point (maze is disconnected)")
        elif regions > 1:
            errors.append(f"maze is disconnected: found {regions} separate open regions")

        return self._result(not errors, errors, regions, connected)

    @staticmethod
    def _result(valid: bool, errors: List[str], regions: Optional[int],
                connected: Optional[bool]) -> Dict[str, Any]:
        return {
            "valid": bool(valid),
            "errors": list(errors),
            "error_message": "; ".join(errors),
            "connected": connected,
            "region_count": regions,
        }
