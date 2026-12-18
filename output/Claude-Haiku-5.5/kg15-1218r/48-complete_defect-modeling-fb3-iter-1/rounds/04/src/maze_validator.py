"""Maze validation: format, value range, coordinates and connectivity.

``valid`` (alias ``is_valid``) reflects format correctness (type, shape,
numeric dtype, values 0/1), optional coordinate validity, and reachability from
start to end when both are given. Global connectivity of the open cells is
reported through ``connected`` and ``warnings`` without changing validity.
"""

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
              valid (bool) - True when no errors were found,
              is_valid (bool) - same value as valid,
              error_messages (list[str]) - descriptions of every error,
              errors (list[str]) - same list as error_messages,
              warnings (list[str]) - non-fatal observations (e.g. disconnected regions),
              connected (bool) - True when all open cells form one region,
              shape (list[int] or None).
        """
        errors: List[str] = []
        warnings: List[str] = []
        result: Dict[str, Any] = {
            "valid": False,
            "is_valid": False,
            "error_messages": errors,
            "errors": errors,
            "warnings": warnings,
            "connected": False,
            "shape": None,
        }

        if maze_matrix is None:
            errors.append("Invalid maze matrix format: maze matrix is None (no data)")
            return self._finish(result)
        if isinstance(maze_matrix, (str, bytes, dict, set)) or np.isscalar(maze_matrix):
            errors.append(
                "Invalid maze matrix format: incorrect data type "
                f"{type(maze_matrix).__name__}; expected a numeric numpy.ndarray or a "
                "list of lists"
            )
            return self._finish(result)

        try:
            arr = np.asarray(maze_matrix)
        except Exception as exc:  # noqa: BLE001
            errors.append(
                "Invalid maze matrix format: non-numeric or ragged data cannot be "
                f"converted to a numeric array ({exc})"
            )
            return self._finish(result)

        result["shape"] = list(arr.shape)
        if arr.size == 0:
            errors.append("Invalid maze matrix format: maze matrix is empty")
            return self._finish(result)
        if arr.ndim != 2:
            errors.append(
                "Invalid maze matrix format: maze matrix must be 2-dimensional "
                f"(rows x columns), got {arr.ndim} dimension(s)"
            )
            return self._finish(result)
        if arr.dtype != bool and not np.issubdtype(arr.dtype, np.number):
            errors.append(
                "Invalid maze matrix format: non-numeric values with data type "
                f"{arr.dtype}; values must be numeric"
            )
            return self._finish(result)

        invalid = ~np.isin(arr, (0, 1))
        if invalid.any():
            positions = np.argwhere(invalid)[:3].tolist()
            errors.append(
                "Invalid maze matrix values: values out of range, must be 0 (open) or "
                f"1 (wall); found {int(invalid.sum())} invalid value(s), e.g. at {positions}"
            )
            return self._finish(result)

        maze = arr.astype(np.uint8)
        start = self._check_optional_point(maze, start_point, "start_point", errors)
        end = self._check_optional_point(maze, end_point, "end_point", errors)

        if not np.any(maze == OPEN):
            warnings.append("Maze has no open cells")
        elif not is_connected(maze):
            result["connected"] = False
            warnings.append("Open cells form more than one region (maze is disconnected)")
        else:
            result["connected"] = True

        if start is not None and end is not None and np.any(maze == OPEN):
            dist = bfs_distances(maze, start)
            if dist[end] < 0:
                errors.append(
                    f"End point {[end[0], end[1]]} is not reachable from start point "
                    f"{[start[0], start[1]]}"
                )

        return self._finish(result)

    @staticmethod
    def _finish(result: Dict[str, Any]) -> Dict[str, Any]:
        """Set both validity keys from the collected error list."""
        is_ok = len(result["error_messages"]) == 0
        result["valid"] = is_ok
        result["is_valid"] = is_ok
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
            errors.append(f"Invalid {name}: {exc}")
            return None
        rows, cols = maze.shape
        if not (0 <= row < rows and 0 <= col < cols):
            errors.append(
                f"Invalid {name}: {[row, col]} is out of bounds for a maze of size "
                f"{rows}x{cols}"
            )
            return None
        if maze[row, col] != OPEN:
            errors.append(f"Invalid {name}: {[row, col]} is a wall, not an open cell")
            return None
        return row, col
