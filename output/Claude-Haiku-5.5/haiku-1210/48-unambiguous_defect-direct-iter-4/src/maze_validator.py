"""Maze validation: format, endpoint and connectivity checks."""

from typing import Any, Dict, List, Optional

import numpy as np

from algorithms.common import (bfs_distances, count_open_components, parse_point,
                               validate_maze_array)


class MazeValidator:
    """Validate maze matrices and optional start/end points."""

    def validate(self, maze_matrix: Any, start_point: Any = None,
                 end_point: Any = None) -> Dict[str, Any]:
        """Validate a maze.

        Returns a dict with:
          valid (bool), errors (list[str]), error_message (str or None),
          shape, components (int), connected (bool), start_point, end_point.
        """
        errors: List[str] = []
        report: Dict[str, Any] = {
            "valid": False, "errors": errors, "error_message": None, "shape": None,
            "components": 0, "connected": False, "start_point": None, "end_point": None,
        }
        try:
            grid = validate_maze_array(maze_matrix)
        except ValueError as exc:
            errors.append(str(exc))
            return self._finish(report)

        report["shape"] = [int(grid.shape[0]), int(grid.shape[1])]
        if not np.any(grid == 0):
            errors.append("maze contains no path cells")
        else:
            components = count_open_components(grid)
            report["components"] = components
            if components > 1:
                errors.append(f"maze is disconnected: path cells form {components} separate regions")
            else:
                report["connected"] = True

        start = self._check_point(grid, start_point, "start_point", errors)
        end = self._check_point(grid, end_point, "end_point", errors)
        if start is not None:
            report["start_point"] = [start[0], start[1]]
        if end is not None:
            report["end_point"] = [end[0], end[1]]
        if start is not None and end is not None:
            if end not in bfs_distances(grid, start):
                errors.append("end_point is not reachable from start_point")
        return self._finish(report)

    @staticmethod
    def _check_point(grid: np.ndarray, point: Any, name: str,
                     errors: List[str]) -> Optional[tuple]:
        if point is None:
            return None
        try:
            coord = parse_point(point, grid.shape, name)
        except ValueError as exc:
            errors.append(str(exc))
            return None
        if grid[coord] != 0:
            errors.append(f"{name} {list(coord)} is a wall cell")
            return None
        return coord

    @staticmethod
    def _finish(report: Dict[str, Any]) -> Dict[str, Any]:
        report["valid"] = len(report["errors"]) == 0
        report["error_message"] = "; ".join(report["errors"]) if report["errors"] else None
        return report
