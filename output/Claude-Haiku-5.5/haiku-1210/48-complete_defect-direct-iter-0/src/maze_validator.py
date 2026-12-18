"""Maze matrix and point validation."""

from typing import Any, Dict, List, Optional

import numpy as np

from algorithms.common import (
    count_open_regions,
    in_bounds,
    reachable,
    to_matrix,
    to_point,
)
from config import PATH, WALL


class MazeValidator:
    """Checks maze format, value range, point validity and connectivity."""

    def validate(
        self,
        maze_matrix: Any,
        start_point: Any = None,
        end_point: Any = None,
    ) -> Dict[str, Any]:
        """Validate a maze and optional start/end points.

        Returns:
            dict with:
              valid (bool), errors (list[str]), message (str), shape (tuple or None)
        """
        try:
            maze = to_matrix(maze_matrix)
        except (TypeError, ValueError) as exc:
            return self._report(False, [f"invalid maze matrix: {exc}"], None)

        errors: List[str] = []
        shape = maze.shape
        points = {}
        for name, point in (("start_point", start_point), ("end_point", end_point)):
            if point is None:
                continue
            try:
                p = to_point(point, name)
            except (TypeError, ValueError) as exc:
                errors.append(str(exc))
                continue
            if not in_bounds(shape, p):
                errors.append(f"{name} {list(p)} is out of bounds for maze shape {shape}")
            elif maze[p] == WALL:
                errors.append(f"{name} {list(p)} is a wall cell")
            else:
                points[name] = p

        open_regions = count_open_regions(maze)
        if open_regions == 0:
            errors.append("maze has no open cells")
        elif open_regions > 1:
            errors.append(
                f"maze is disconnected: {open_regions} separate open regions found"
            )

        if "start_point" in points and "end_point" in points:
            if not reachable(maze, points["start_point"], points["end_point"]):
                errors.append("no path exists between start_point and end_point")

        return self._report(not errors, errors, shape)

    @staticmethod
    def _report(valid: bool, errors: List[str], shape: Optional[tuple]) -> Dict[str, Any]:
        if valid:
            message = "maze is valid"
        else:
            message = "; ".join(errors)
        return {
            "valid": bool(valid),
            "errors": list(errors),
            "message": message,
            "shape": shape,
        }
