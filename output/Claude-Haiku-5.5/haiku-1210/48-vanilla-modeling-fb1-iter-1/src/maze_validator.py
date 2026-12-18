"""Maze format, connectivity and reachability validation."""

from __future__ import annotations

from typing import Any, Dict, List, Optional, Tuple

import numpy as np

from utils.grid import bfs_distances, count_components, normalize_point


class MazeValidator:
    """Validates maze matrices and reports every detected problem."""

    def validate(self, maze_matrix, start_point=None, end_point=None) -> Dict[str, Any]:
        """Validate a maze.

        Checks: ndarray type, uint8 dtype, numeric values, 2-D shape, non-empty,
        values only 0/1, optional start/end bounds and open-cell status,
        connectivity (single path region) and start-to-end reachability.

        Returns:
            dict with keys: valid (bool), error_messages (list of str),
            is_connected (bool), path_region_count (int), reachable (bool or None).
        """
        errors: List[str] = []
        info: Dict[str, Any] = {
            "is_connected": False,
            "path_region_count": 0,
            "reachable": None,
        }

        if not isinstance(maze_matrix, np.ndarray):
            errors.append(
                f"Maze matrix must be a numpy.ndarray, got {type(maze_matrix).__name__}"
            )
            return self._result(errors, info)

        if maze_matrix.dtype != np.uint8:
            errors.append(
                f"Incorrect data type {maze_matrix.dtype}: maze matrix must be uint8"
            )

        is_numeric = np.issubdtype(maze_matrix.dtype, np.number) or maze_matrix.dtype == np.bool_
        if not is_numeric:
            errors.append(f"Maze matrix contains non-numeric data (dtype {maze_matrix.dtype})")
            return self._result(errors, info)

        if maze_matrix.ndim != 2:
            errors.append(
                f"Incorrect shape {maze_matrix.shape}: maze matrix must be 2-dimensional"
            )
            return self._result(errors, info)

        if maze_matrix.size == 0:
            errors.append("Maze matrix is empty")
            return self._result(errors, info)

        invalid = ~np.isin(maze_matrix, (0, 1))
        if invalid.any():
            bad_values = np.unique(maze_matrix[invalid])[:5].tolist()
            errors.append(
                f"Maze matrix contains {int(invalid.sum())} value(s) other than 0 and 1 "
                f"(examples: {bad_values})"
            )
            return self._result(errors, info)

        rows, cols = maze_matrix.shape
        open_mask = maze_matrix == 0

        start, end, endpoints_ok = self._check_endpoints(
            maze_matrix, start_point, end_point, errors
        )

        regions = count_components(open_mask)
        info["path_region_count"] = regions
        if regions == 0:
            errors.append("Maze contains no path cells (value 0)")
        elif regions > 1:
            errors.append(
                f"Maze is not connected: found {regions} separate path regions"
            )
        else:
            info["is_connected"] = True

        if start is not None and end is not None and endpoints_ok and regions > 0:
            dist = bfs_distances(open_mask, start)
            reachable = bool(dist[end[0], end[1]] >= 0)
            info["reachable"] = reachable
            if not reachable:
                errors.append(
                    f"End point {list(end)} is not reachable from start point {list(start)}"
                )

        return self._result(errors, info)

    @staticmethod
    def _check_endpoints(maze: np.ndarray, start_point, end_point, errors: List[str]):
        rows, cols = maze.shape
        results: Dict[str, Optional[Tuple[int, int]]] = {"start_point": None, "end_point": None}
        ok = True
        for name, point in (("start_point", start_point), ("end_point", end_point)):
            if point is None:
                continue
            try:
                r, c = normalize_point(point, name)
            except ValueError as exc:
                errors.append(str(exc))
                ok = False
                continue
            if not (0 <= r < rows and 0 <= c < cols):
                errors.append(
                    f"{name} {[r, c]} is out of bounds for a {rows}x{cols} maze"
                )
                ok = False
            elif maze[r, c] != 0:
                errors.append(f"{name} {[r, c]} is a wall, not a path cell")
                ok = False
            else:
                results[name] = (r, c)
        return results["start_point"], results["end_point"], ok

    @staticmethod
    def _result(errors: List[str], info: Dict[str, Any]) -> Dict[str, Any]:
        return {
            "valid": len(errors) == 0,
            "error_messages": list(errors),
            "is_connected": info["is_connected"],
            "path_region_count": info["path_region_count"],
            "reachable": info["reachable"],
        }
