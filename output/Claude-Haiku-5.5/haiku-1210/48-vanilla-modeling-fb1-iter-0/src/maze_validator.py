"""Maze format and structure validation."""

from __future__ import annotations

from typing import Any, Dict, List, Optional

import numpy as np

from algorithms.common import bfs_distances, count_components, parse_coordinate


class MazeValidator:
    """Validates maze matrices and optional start/end reachability."""

    def __init__(self, check_connectivity: bool = True) -> None:
        self.check_connectivity = check_connectivity

    @staticmethod
    def _result(errors: List[str], info: Dict[str, Any]) -> Dict[str, Any]:
        output = {"valid": not errors, "is_valid": not errors, "error_messages": errors}
        output.update(info)
        return output

    def validate(self, maze_matrix: Any, start_point: Optional[Any] = None,
                 end_point: Optional[Any] = None) -> Dict[str, Any]:
        """Validate a maze.

        Checks: ndarray type, non-empty, 2-D shape, uint8 dtype, values only 0/1,
        at least one open cell, connectivity of open cells (optional), and
        reachability from start_point to end_point (when provided).

        Returns:
            dict with valid (bool), error_messages (list[str]), and extra info.
        """
        errors: List[str] = []
        info: Dict[str, Any] = {}

        if not isinstance(maze_matrix, np.ndarray):
            errors.append("Data type error: maze_matrix must be a numpy.ndarray, "
                          f"got {type(maze_matrix).__name__}")
            return self._result(errors, info)
        if maze_matrix.size == 0:
            errors.append("Shape error: maze matrix is empty")
            return self._result(errors, info)
        if maze_matrix.ndim != 2:
            errors.append(f"Shape error: expected a 2-D matrix, got {maze_matrix.ndim}-D "
                          f"with shape {maze_matrix.shape}")
            return self._result(errors, info)
        if maze_matrix.dtype != np.uint8:
            errors.append(f"Data type error: expected dtype uint8, got {maze_matrix.dtype}")
        try:
            valid_mask = (maze_matrix == 0) | (maze_matrix == 1)
        except TypeError:
            errors.append("Data type error: maze_matrix contains non-numeric values")
        else:
            bad_count = int(np.count_nonzero(~valid_mask))
            if bad_count:
                sample = maze_matrix[~valid_mask].flat[0]
                errors.append(f"Value error: {bad_count} element(s) are not 0 or 1 "
                              f"(e.g. {sample})")
        if errors:
            return self._result(errors, info)

        info["shape"] = [int(maze_matrix.shape[0]), int(maze_matrix.shape[1])]
        grid = maze_matrix == 0
        open_count = int(np.count_nonzero(grid))
        info["open_cells"] = open_count
        if open_count == 0:
            errors.append("Structure error: maze has no open (0) cells")
            return self._result(errors, info)

        regions = count_components(grid)
        info["connected_regions"] = regions
        info["is_connected"] = regions == 1
        if self.check_connectivity and regions > 1:
            errors.append(f"Connectivity error: open cells form {regions} disconnected regions")

        start = None
        end = None
        if start_point is not None:
            start, err = parse_coordinate(start_point, maze_matrix.shape, "start_point")
            if err is not None:
                errors.append(f"Coordinate error: {err}")
                start = None
            elif not grid[start]:
                errors.append(f"Coordinate error: start_point {list(start)} is a wall")
                start = None
        if end_point is not None:
            end, err = parse_coordinate(end_point, maze_matrix.shape, "end_point")
            if err is not None:
                errors.append(f"Coordinate error: {err}")
                end = None
            elif not grid[end]:
                errors.append(f"Coordinate error: end_point {list(end)} is a wall")
                end = None
        if start is not None and end is not None:
            reachable = bfs_distances(grid, start)
            if end not in reachable:
                errors.append(f"Reachability error: end_point {list(end)} is not reachable "
                              f"from start_point {list(start)}")
        return self._result(errors, info)
