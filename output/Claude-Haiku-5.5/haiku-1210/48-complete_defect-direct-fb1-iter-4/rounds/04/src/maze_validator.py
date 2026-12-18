"""Maze matrix and coordinate validation."""

from __future__ import annotations

from typing import Any, Dict, List, Optional

import numpy as np

from algorithms.common import (
    bfs_distances,
    count_components,
    normalize_point,
    open_grid,
)


class MazeValidator:
    """Validates maze matrices, optional start/end points, and connectivity."""

    def validate(self, maze_matrix: Any, start_point: Any = None, end_point: Any = None) -> Dict[str, Any]:
        """Validate a maze matrix and optional start/end coordinates.

        Format problems (non-numeric data, wrong dimensions, values other than
        0/1, bad or out-of-bounds coordinates, wall start/end) make the maze
        invalid. Connectivity is reported separately: a well-formed maze whose
        open cells form several regions stays valid, with connected=False and
        a warning.

        Returns a dict with keys:
          valid (bool): True when there are no errors.
          errors (list[str]): descriptions of every problem found.
          warnings (list[str]): non-fatal issues such as disconnected regions
                                or an unreachable end point.
          error_message (str): errors joined by "; " (empty when valid).
          connected (bool | None): True if all open cells form one region.
          shape (list[int] | None): [rows, cols] when the matrix is well formed.
        """
        errors: List[str] = []
        warnings: List[str] = []
        result: Dict[str, Any] = {
            "valid": False,
            "errors": errors,
            "warnings": warnings,
            "error_message": "",
            "connected": None,
            "shape": None,
        }

        if maze_matrix is None:
            errors.append("maze matrix is None")
            return self._finish(result)

        try:
            arr = np.asarray(maze_matrix)
        except (ValueError, TypeError) as exc:
            errors.append(f"maze matrix cannot be converted to an array: {exc}")
            return self._finish(result)

        if arr.size == 0:
            errors.append("maze matrix is empty")
        if arr.ndim != 2:
            errors.append(f"maze matrix must be 2-dimensional, got {arr.ndim} dimension(s)")
        if arr.dtype.kind not in "biuf":
            errors.append(f"maze matrix must contain numeric values, got dtype {arr.dtype}")
        if errors:
            return self._finish(result)

        allowed = np.isin(arr, (0, 1))
        if not allowed.all():
            bad = np.unique(arr[~allowed])[:5].tolist()
            errors.append(f"maze matrix contains values other than 0 (open) and 1 (wall): {bad}")
            return self._finish(result)

        rows, cols = int(arr.shape[0]), int(arr.shape[1])
        result["shape"] = [rows, cols]

        start: Optional[List[int]] = None
        end: Optional[List[int]] = None
        if start_point is not None:
            try:
                start = normalize_point(start_point, "start_point")
            except ValueError as exc:
                errors.append(str(exc))
        if end_point is not None:
            try:
                end = normalize_point(end_point, "end_point")
            except ValueError as exc:
                errors.append(str(exc))

        for name, p in (("start_point", start), ("end_point", end)):
            if p is None:
                continue
            if not (0 <= p[0] < rows and 0 <= p[1] < cols):
                errors.append(f"{name} {p} is out of bounds for maze of shape ({rows}, {cols})")
            elif arr[p[0], p[1]] != 0:
                errors.append(f"{name} {p} is a wall cell")

        grid = open_grid(arr)
        open_count = sum(sum(1 for v in row if v) for row in grid)
        if open_count == 0:
            errors.append("maze has no open cells")
        else:
            components = count_components(grid, rows, cols)
            result["connected"] = components == 1
            if components > 1:
                warnings.append(f"maze is disconnected: {components} separate open regions")
            if start is not None and end is not None and not errors:
                dist = bfs_distances(grid, rows, cols, start)
                if dist[end[0]][end[1]] < 0:
                    warnings.append(f"end_point {end} is unreachable from start_point {start}")

        return self._finish(result)

    def check_connectivity(self, maze_matrix: Any) -> bool:
        """Return True if the maze is well formed and all open cells are connected."""
        report = self.validate(maze_matrix)
        return bool(report["valid"] and report["connected"])

    @staticmethod
    def _finish(result: Dict[str, Any]) -> Dict[str, Any]:
        result["valid"] = len(result["errors"]) == 0
        result["error_message"] = "; ".join(result["errors"])
        return result
