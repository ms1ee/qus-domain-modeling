"""Maze validation: format, value range, start/end points and connectivity."""

from collections import deque
from typing import Any, Dict, List, Optional

import numpy as np

from utils.coords import in_bounds, neighbors, point_to_list, to_point, Point


class MazeValidator:
    """Validates maze matrices and optional start/end coordinates."""

    def validate(
        self,
        maze_matrix: Any,
        start_point: Any = None,
        end_point: Any = None,
        require_connected: bool = True,
    ) -> Dict[str, Any]:
        """Validate a maze.

        Args:
            maze_matrix: 2D numpy array with values 0 (open) or 1 (wall).
            start_point: optional [row, column] start coordinate.
            end_point: optional [row, column] end coordinate.
            require_connected: if True, disconnected open regions and an
                unreachable end point are reported as errors; otherwise
                they are reported as warnings.

        Returns:
            dict with keys: valid (bool), errors (list[str]),
            warnings (list[str]), connected (bool or None), message (str),
            start_point, end_point (normalized lists or None).
        """
        errors: List[str] = []
        warnings: List[str] = []
        result: Dict[str, Any] = {
            "valid": False,
            "connected": None,
            "errors": errors,
            "warnings": warnings,
            "message": "",
            "start_point": None,
            "end_point": None,
        }

        try:
            if not self._check_format(maze_matrix, errors):
                return self._finish(result)

            maze = maze_matrix
            passable = maze == 0
            open_count = int(np.count_nonzero(passable))
            if open_count == 0:
                errors.append("maze contains no open cells (value 0)")
                return self._finish(result)

            first_open = tuple(int(x) for x in np.argwhere(passable)[0])
            reached = self._flood(passable, first_open)
            connected = len(reached) == open_count
            result["connected"] = connected
            if not connected:
                message = (
                    f"maze is not fully connected: {open_count - len(reached)} open cells "
                    f"are unreachable from the first open cell {point_to_list(first_open)}"
                )
                if require_connected:
                    errors.append(message)
                else:
                    warnings.append(message)

            start = None
            end = None
            if start_point is not None:
                start = self._check_point(start_point, "start_point", maze.shape, passable, errors)
            if end_point is not None:
                end = self._check_point(end_point, "end_point", maze.shape, passable, errors)

            if start is not None:
                result["start_point"] = point_to_list(start)
            if end is not None:
                result["end_point"] = point_to_list(end)

            if start is not None and end is not None and not errors:
                if end not in self._flood(passable, start):
                    message = (
                        f"end point {point_to_list(end)} is unreachable from start point "
                        f"{point_to_list(start)}"
                    )
                    if require_connected:
                        errors.append(message)
                    else:
                        warnings.append(message)
        except Exception as exc:  # pragma: no cover - defensive guard
            errors.append(f"unexpected validation failure: {exc}")

        return self._finish(result)

    @staticmethod
    def _finish(result: Dict[str, Any]) -> Dict[str, Any]:
        result["valid"] = len(result["errors"]) == 0
        if result["valid"]:
            message = "Maze validation passed"
            if result["warnings"]:
                message += " with warnings: " + "; ".join(result["warnings"])
        else:
            message = "; ".join(result["errors"])
        result["message"] = message
        return result

    @staticmethod
    def _check_format(maze: Any, errors: List[str]) -> bool:
        if maze is None:
            errors.append("maze_matrix is None; expected a numpy.ndarray")
            return False
        if not isinstance(maze, np.ndarray):
            errors.append(f"maze_matrix must be a numpy.ndarray, got {type(maze).__name__}")
            return False
        if maze.size == 0:
            errors.append("maze_matrix is empty")
            return False
        if maze.ndim != 2:
            errors.append(f"maze_matrix must be 2-dimensional, got {maze.ndim} dimensions")
            return False
        is_numeric = (
            np.issubdtype(maze.dtype, np.integer)
            or np.issubdtype(maze.dtype, np.floating)
            or maze.dtype == np.bool_
        )
        if not is_numeric:
            errors.append(f"maze_matrix must contain numeric values, got dtype {maze.dtype}")
            return False
        invalid = [v for v in np.unique(maze).tolist() if v not in (0, 1)]
        if invalid:
            errors.append(
                f"maze values must be 0 (open) or 1 (wall); found invalid values {invalid[:5]}"
            )
            return False
        return True

    @staticmethod
    def _check_point(
        value: Any,
        name: str,
        shape: tuple,
        passable: np.ndarray,
        errors: List[str],
    ) -> Optional[Point]:
        try:
            point = to_point(value, name)
        except (TypeError, ValueError) as exc:
            errors.append(f"{name} is invalid: {exc}")
            return None
        if not in_bounds(point, shape):
            errors.append(f"{name} {point_to_list(point)} is out of bounds for maze shape {shape}")
            return None
        if not passable[point]:
            errors.append(f"{name} {point_to_list(point)} is a wall")
            return None
        return point

    @staticmethod
    def _flood(passable: np.ndarray, start: Point) -> set:
        """Return the set of open cells reachable from start (4-connectivity)."""
        visited = set([start])
        queue = deque([start])
        while queue:
            node = queue.popleft()
            for nb in neighbors(node, passable.shape):
                if passable[nb] and nb not in visited:
                    visited.add(nb)
                    queue.append(nb)
        return visited
