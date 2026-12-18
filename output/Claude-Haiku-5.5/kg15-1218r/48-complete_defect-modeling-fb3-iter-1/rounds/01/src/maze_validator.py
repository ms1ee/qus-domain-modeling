"""Maze validation: format, value range, coordinates and connectivity."""

from __future__ import annotations

from typing import Any, Dict, List, Optional, Tuple

import numpy as np

from algorithms.common import OPEN, bfs_distances, is_connected, to_coordinate


class MazeValidator:
    """Validates maze matrices and optional start/end coordinates."""

    def validate(
        self,
        maze_matrix: Any,
        start_point: Any = None,
        end_point: Any = None,
    ) -> Dict[str, Any]:
        """Validate a maze.

        Format checks run in this order: input type, emptiness, dimensionality,
        numeric data type, and value range (only 0 and 1).

        Returns:
            dict with:
              valid (bool) - True when no problems were found,
              error_messages (list[str]) - descriptions of every problem,
              connected (bool) - True when all open cells form one region,
              shape (list[int] or None).
        """
        errors: List[str] = []
        result: Dict[str, Any] = {
            "valid": False,
            "error_messages": errors,
            "connected": False,
            "shape": None,
        }

        if maze_matrix is None:
            errors.append("Maze matrix is None; a maze matrix is required")
            return result
        if isinstance(maze_matrix, (str, bytes, dict, set)) or np.isscalar(maze_matrix):
            errors.append(
                "Incorrect data type: maze matrix must be a numpy.ndarray or a list of "
                f"lists, got {type(maze_matrix).__name__}"
            )
            return result

        try:
            arr = np.asarray(maze_matrix)
        except Exception as exc:  # noqa: BLE001
            errors.append(
                f"Maze matrix cannot be converted to a numeric array (invalid format): {exc}"
            )
            return result

        result["shape"] = list(arr.shape)
        if arr.size == 0:
            errors.append("Maze matrix is empty")
            return result
        if arr.ndim != 2:
            errors.append(
                f"Maze matrix must be 2-dimensional (rows x columns), got {arr.ndim} dimension(s)"
            )
            return result
        if arr.dtype != bool and not np.issubdtype(arr.dtype, np.number):
            errors.append(
                f"Maze matrix contains non-numeric values (invalid data type {arr.dtype})"
            )
            return result

        invalid = ~np.isin(arr, (0, 1))
        if invalid.any():
            positions = np.argwhere(invalid)[:3].tolist()
            errors.append(
                "Maze matrix values out of range: values must be 0 (open) or 1 (wall); "
                f"found {int(invalid.sum())} invalid value(s), e.g. at {positions}"
            )
            return result

        maze = arr.astype(np.uint8)
        start = self._check_optional_point(maze, start_point, "start_point", errors)
        end = self._check_optional_point(maze, end_point, "end_point", errors)

        if not np.any(maze == OPEN):
            errors.append("Maze has no open cells")
        elif not is_connected(maze):
            errors.append("Maze is disconnected: open cells form more than one region")
        else:
            result["connected"] = True

        if result["connected"] and start is not None and end is not None:
            dist = bfs_distances(maze, start)
            if dist[end] < 0:
                errors.append(
                    f"End point {[end[0], end[1]]} is not reachable from start point "
                    f"{[start[0], start[1]]}"
                )

        result["valid"] = len(errors) == 0
        return result

    @staticmethod
    def _check_optional_point(
        maze: np.ndarray,
        point: Any,
        name: str,
        errors: List[str],
    ) -> Optional[Tuple[int, int]]:
        """Validate an optional coordinate, appending any problem to errors."""
        if point is None:
            return None
        try:
            row, col = to_coordinate(point, name)
        except ValueError as exc:
            errors.append(str(exc))
            return None
        rows, cols = maze.shape
        if not (0 <= row < rows and 0 <= col < cols):
            errors.append(
                f"{name} {[row, col]} is out of bounds for a maze of size {rows}x{cols}"
            )
            return None
        if maze[row, col] != OPEN:
            errors.append(f"{name} {[row, col]} is a wall, not an open cell")
            return None
        return row, col
