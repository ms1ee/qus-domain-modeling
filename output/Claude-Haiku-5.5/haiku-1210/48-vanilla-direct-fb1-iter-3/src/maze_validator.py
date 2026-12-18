"""Maze format and connectivity validation."""
from __future__ import annotations

from typing import Any, Dict, List, Optional

import numpy as np

from algorithms.common import Cell, bfs_distances, count_open_regions, to_cell


class MazeValidator:
    """Validates maze matrices and optional start/end points."""

    def check_matrix_format(self, maze_matrix: Any) -> List[str]:
        """Return a list of format errors (empty when the matrix is well formed)."""
        if maze_matrix is None:
            return ["maze matrix is None"]
        if not isinstance(maze_matrix, np.ndarray):
            return [f"maze matrix must be a numpy.ndarray, got {type(maze_matrix).__name__}"]

        errors: List[str] = []
        if maze_matrix.ndim != 2:
            errors.append(f"maze matrix must be 2-dimensional, got shape {maze_matrix.shape}")
        if maze_matrix.size == 0:
            errors.append("maze matrix is empty")
        if maze_matrix.dtype != np.uint8:
            errors.append(f"maze matrix must have dtype uint8, got {maze_matrix.dtype}")
        if maze_matrix.size:
            if maze_matrix.dtype.kind in "biuf":
                if not np.isin(maze_matrix, (0, 1)).all():
                    errors.append("maze matrix contains values other than 0 and 1")
            else:
                errors.append("maze matrix contains non-numeric values")
        return errors

    def validate(self, maze_matrix: Any, start_point: Any = None, end_point: Any = None) -> Dict[str, Any]:
        """Validate format, connectivity and (optionally) start/end reachability.

        Returns a dict with keys: valid (bool), errors (list[str]),
        message (str), connected (bool or None), region_count (int or None),
        reachable (bool or None).
        """
        errors = self.check_matrix_format(maze_matrix)
        report: Dict[str, Any] = {
            "valid": False,
            "errors": errors,
            "message": "",
            "connected": None,
            "region_count": None,
            "reachable": None,
        }
        if not errors:
            region_count = count_open_regions(maze_matrix)
            report["region_count"] = region_count
            report["connected"] = region_count == 1
            if region_count == 0:
                errors.append("maze has no open path cells")
            elif region_count > 1:
                errors.append(f"maze is not connected: {region_count} separate open regions found")

            start = self._check_point(maze_matrix, start_point, "start_point", errors)
            end = self._check_point(maze_matrix, end_point, "end_point", errors)
            if start is not None and end is not None:
                reachable = end in bfs_distances(maze_matrix, start)
                report["reachable"] = reachable
                if not reachable:
                    errors.append(f"end_point {list(end)} is not reachable from start_point {list(start)}")

        report["valid"] = not errors
        report["message"] = "Maze is valid" if not errors else "; ".join(errors)
        return report

    @staticmethod
    def _check_point(maze: np.ndarray, point: Any, name: str, errors: List[str]) -> Optional[Cell]:
        if point is None:
            return None
        cell = to_cell(point)
        if cell is None:
            errors.append(f"{name} must be a [row, column] pair of integers")
            return None
        r, c = cell
        h, w = maze.shape
        if not (0 <= r < h and 0 <= c < w):
            errors.append(f"{name} {list(cell)} is out of bounds for maze shape {(h, w)}")
            return None
        if maze[r, c] != 0:
            errors.append(f"{name} {list(cell)} is a wall")
            return None
        return cell
