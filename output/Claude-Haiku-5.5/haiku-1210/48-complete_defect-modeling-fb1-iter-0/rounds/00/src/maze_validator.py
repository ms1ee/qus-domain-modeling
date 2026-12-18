"""Maze validation: format, value range, connectivity and point checks."""

from __future__ import annotations

from typing import Any, Dict, List, Optional

import numpy as np

from algorithms._common import as_matrix, count_components, parse_point, reachable_mask


class MazeValidator:
    """Validates maze matrices and optional start/end points."""

    def __init__(self) -> None:
        self.name = "MazeValidator"
        self.allowed_values: List[int] = [0, 1]

    def check_format(self, maze_matrix: Any) -> List[str]:
        """Check type, dimensionality, emptiness and value range.

        Returns:
            A list of error messages. Empty when the format is valid.
        """
        try:
            grid = as_matrix(maze_matrix)
        except ValueError as exc:
            return [str(exc)]
        except Exception as exc:  # defensive
            return [f"unexpected format failure: {exc}"]
        allowed = np.isin(grid, self.allowed_values)
        if not allowed.all():
            bad = np.unique(grid[~allowed])
            return [f"maze_matrix contains values outside {self.allowed_values}: {bad[:5].tolist()}"]
        return []

    def validate(self, maze_matrix: Any, start_point: Optional[Any] = None, end_point: Optional[Any] = None) -> Dict[str, Any]:
        """Validate a maze and optional start/end points.

        Args:
            maze_matrix: Maze matrix to validate.
            start_point: Optional [row, col] start point.
            end_point: Optional [row, col] end point.

        Returns:
            Dict with keys: valid (bool) and error_messages (list of str).
        """
        errors: List[str] = []
        try:
            errors.extend(self.check_format(maze_matrix))
            if not errors:
                grid = np.asarray(maze_matrix)
                open_mask = grid == 0
                if not open_mask.any():
                    errors.append("maze has no open cells (no value 0)")
                else:
                    regions = count_components(open_mask)
                    if regions > 1:
                        errors.append(f"maze is disconnected: open cells form {regions} separate regions")

                points = {}
                for name, point in (("start_point", start_point), ("end_point", end_point)):
                    if point is None:
                        continue
                    try:
                        points[name] = parse_point(point, grid.shape, name)
                    except ValueError as exc:
                        errors.append(str(exc))
                for name, coord in points.items():
                    if not open_mask[coord]:
                        errors.append(f"{name} {list(coord)} is a wall")
                if "start_point" in points and "end_point" in points:
                    start, end = points["start_point"], points["end_point"]
                    if open_mask[start] and open_mask[end]:
                        if not reachable_mask(open_mask, start)[end]:
                            errors.append("no path exists between start_point and end_point")
        except Exception as exc:  # defensive: never crash the caller
            errors.append(f"unexpected validation failure: {exc}")
        return {"valid": not errors, "error_messages": errors}
