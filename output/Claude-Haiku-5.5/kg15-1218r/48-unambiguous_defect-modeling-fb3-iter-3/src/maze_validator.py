"""Maze validation: format checks, endpoint checks and connectivity checks."""

from typing import Any, Dict, List, Optional

import numpy as np

from algorithms.common import (
    PATH_VALUE,
    coerce_maze_matrix,
    count_open_regions,
    flood_fill,
    in_bounds,
    normalize_point,
)


class MazeValidator:
    """Validate maze matrices and optional endpoints.

    In strict mode the outer border of the maze must consist only of walls.
    """

    def __init__(self, strict_mode: bool = False):
        self.strict_mode = bool(strict_mode)

    def validate(self, maze_matrix: Any, start_point: Any = None,
                 end_point: Any = None) -> Dict[str, Any]:
        """Validate a maze.

        Returns a dict with keys: valid (bool), is_valid (bool), error_messages (list[str]).
        """
        try:
            maze = coerce_maze_matrix(maze_matrix)
        except ValueError as exc:
            return self._result([f"invalid maze matrix: {exc}"])

        errors: List[str] = []
        if self.strict_mode:
            border = np.concatenate([maze[0, :], maze[-1, :], maze[:, 0], maze[:, -1]])
            if np.any(border == PATH_VALUE):
                errors.append("strict mode: outer border must consist entirely of walls")

        if np.count_nonzero(maze == PATH_VALUE) == 0:
            errors.append("maze contains no open (path) cells")

        start = self._parse_endpoint(maze, start_point, "start_point", errors)
        end = self._parse_endpoint(maze, end_point, "end_point", errors)
        if errors:
            return self._result(errors)

        if start is not None and end is not None:
            if end not in flood_fill(maze, start):
                errors.append(
                    f"no path exists between start {list(start)} and end {list(end)}: "
                    "maze is disconnected"
                )
        else:
            regions = count_open_regions(maze)
            if regions > 1:
                errors.append(f"maze is disconnected: found {regions} separate open regions")
        return self._result(errors)

    @staticmethod
    def _parse_endpoint(maze: np.ndarray, point: Any, name: str,
                        errors: List[str]) -> Optional[tuple]:
        if point is None:
            return None
        try:
            row, col = normalize_point(point, name)
        except ValueError as exc:
            errors.append(str(exc))
            return None
        if not in_bounds(maze.shape, row, col):
            errors.append(f"{name} {[row, col]} is out of bounds for maze of shape {maze.shape}")
            return None
        if maze[row, col] != PATH_VALUE:
            errors.append(f"{name} {[row, col]} is a wall cell")
            return None
        return row, col

    @staticmethod
    def _result(errors: List[str]) -> Dict[str, Any]:
        valid = len(errors) == 0
        return {"valid": valid, "is_valid": valid, "error_messages": list(errors)}
