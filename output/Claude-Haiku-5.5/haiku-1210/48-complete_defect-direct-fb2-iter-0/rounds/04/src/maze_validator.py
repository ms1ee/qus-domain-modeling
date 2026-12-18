"""Maze validation: matrix format, value range, coordinate bounds and connectivity."""
from __future__ import annotations

from typing import Any, Dict, List, Optional

import numpy as np

from utils.grid import (
    Coord,
    analyze_matrix,
    check_point_in_maze,
    count_components,
    parse_point,
    reachable_set,
)
from config import OPEN_VALUE


class MazeValidator:
    """Validates maze matrices and optional start/end coordinates."""

    def validate(
        self,
        maze_matrix: Any,
        start_point: Any = None,
        end_point: Any = None,
    ) -> Dict[str, Any]:
        """Validate a maze matrix and optionally its start and end points.

        Format checks (numpy.ndarray type, integer dtype, 2-D, non-empty, values
        0/1) and point checks (bounds, not a wall, reachability when both points
        are given) determine ``valid``. Whole-maze connectivity and the absence
        of open cells are reported via ``connected`` and ``warnings``.

        Args:
            maze_matrix: Maze matrix as a numpy.ndarray with integer values 0/1.
            start_point: Optional [row, column] start coordinate.
            end_point: Optional [row, column] end coordinate.

        Returns:
            Dictionary with:
                valid (bool): True when no errors were found.
                connected (bool): True when all open cells form one region.
                errors (list[str]): Descriptive error messages.
                warnings (list[str]): Non-fatal observations.
                error_message (str): All errors joined by "; " (empty when valid).
                open_cells (int), wall_cells (int), components (int).
        """
        errors: List[str] = []
        warnings: List[str] = []
        result: Dict[str, Any] = {
            "valid": False,
            "connected": False,
            "errors": errors,
            "warnings": warnings,
            "error_message": "",
            "open_cells": 0,
            "wall_cells": 0,
            "components": 0,
        }
        try:
            self._validate_into(result, errors, warnings, maze_matrix, start_point, end_point)
        except Exception as exc:  # defensive: validation must never crash
            errors.append(f"unexpected validation failure: {exc}")
        return self._finish(result)

    def _validate_into(
        self,
        result: Dict[str, Any],
        errors: List[str],
        warnings: List[str],
        maze_matrix: Any,
        start_point: Any,
        end_point: Any,
    ) -> None:
        if maze_matrix is None:
            errors.append("maze matrix is None")
            return
        if not isinstance(maze_matrix, np.ndarray):
            errors.append(
                f"maze matrix must be a numpy.ndarray, got {type(maze_matrix).__name__}"
            )
            return
        if maze_matrix.dtype.kind not in "iu":
            errors.append(
                f"maze matrix must have an integer dtype (e.g. uint8), got {maze_matrix.dtype}"
            )
            return

        try:
            maze = analyze_matrix(maze_matrix)
        except (TypeError, ValueError) as exc:
            errors.append(str(exc))
            return

        grid = maze.tolist()
        open_count = int(np.count_nonzero(maze == OPEN_VALUE))
        result["open_cells"] = open_count
        result["wall_cells"] = int(maze.size - open_count)

        if open_count == 0:
            warnings.append("maze has no open cells (all values are walls)")
        else:
            components = count_components(grid)
            result["components"] = components
            if components > 1:
                warnings.append(
                    f"maze is disconnected: found {components} separate open regions"
                )
            else:
                result["connected"] = True

        start = self._check_point(maze, start_point, "start_point", errors)
        end = self._check_point(maze, end_point, "end_point", errors)
        if start is not None and end is not None and open_count > 0:
            if end not in reachable_set(grid, start):
                errors.append(
                    f"no path exists from start_point {list(start)} to end_point {list(end)}"
                )

    @staticmethod
    def _check_point(
        maze: np.ndarray,
        value: Any,
        name: str,
        errors: List[str],
    ) -> Optional[Coord]:
        """Parse and bounds-check an optional point, appending errors on failure."""
        if value is None:
            return None
        try:
            coord = parse_point(value, name)
            check_point_in_maze(maze, coord, name)
            return coord
        except (TypeError, ValueError) as exc:
            errors.append(str(exc))
            return None

    @staticmethod
    def _finish(result: Dict[str, Any]) -> Dict[str, Any]:
        """Finalize the validation result fields."""
        result["valid"] = len(result["errors"]) == 0
        result["error_message"] = "; ".join(result["errors"])
        return result
