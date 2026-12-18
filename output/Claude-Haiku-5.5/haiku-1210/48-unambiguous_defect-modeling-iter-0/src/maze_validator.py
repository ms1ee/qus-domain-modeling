"""Maze matrix validation (format, endpoints and connectivity)."""

from __future__ import annotations

from typing import Any, Dict, List

import numpy as np

from algorithms.common import WALL, check_maze_matrix, count_open_components, normalize_point


class MazeValidator:
    """Validate maze matrices and optional start/end points."""

    def __init__(self) -> None:
        self.allowed_values = {0, 1}

    def validate(self, maze_matrix: Any, start_point: Any = None, end_point: Any = None) -> Dict[str, Any]:
        """Return {'valid': bool, 'errors': [...], 'message': str}."""
        errors: List[str] = check_maze_matrix(maze_matrix)
        if errors:
            return self._result(errors)

        walls = np.asarray(maze_matrix).astype(np.uint8)
        shape = walls.shape
        for name, point in (("start_point", start_point), ("end_point", end_point)):
            if point is None:
                continue
            try:
                coord = normalize_point(point, name, shape)
            except ValueError as exc:
                errors.append(str(exc))
                continue
            if walls[coord] == WALL:
                errors.append(f"{name} {list(coord)} is a wall")

        components = count_open_components(walls)
        if components == 0:
            errors.append("maze contains no open cells")
        elif components > 1:
            errors.append(
                f"maze is disconnected: found {components} separate open regions"
            )
        return self._result(errors)

    @staticmethod
    def _result(errors: List[str]) -> Dict[str, Any]:
        return {
            "valid": not errors,
            "errors": list(errors),
            "message": "maze is valid" if not errors else "; ".join(errors),
        }
