"""Maze format and reachability validation."""

from __future__ import annotations

from typing import List, Optional

import numpy as np

from algorithms.grid_utils import (
    PATH_VALUE,
    Coord,
    bfs_distances,
    is_in_bounds,
    normalize_point,
)


class MazeValidator:
    """Checks maze matrices and optional start/end points.

    Detected errors: None input, empty matrix, non-integer data types, incorrect
    shapes, values other than 0/1, out-of-bounds or wall endpoints, and endpoints
    that are not reachable from each other.
    """

    def validate(self, maze_matrix, start_point=None, end_point=None) -> dict:
        errors: List[str] = []
        maze = self._check_matrix(maze_matrix, errors)
        start = self._parse_point(start_point, "start_point", errors)
        end = self._parse_point(end_point, "end_point", errors)

        if maze is not None:
            for name, point in (("start_point", start), ("end_point", end)):
                if point is None:
                    continue
                if not is_in_bounds(point, maze.shape):
                    errors.append(
                        f"{name} {list(point)} is outside the maze of shape {maze.shape}"
                    )
                elif maze[point[0], point[1]] != PATH_VALUE:
                    errors.append(f"{name} {list(point)} is a wall, not a path cell")
            if (
                not errors
                and start is not None
                and end is not None
                and start != end
                and not self._reachable(maze, start, end)
            ):
                errors.append(
                    f"end point {list(end)} is not reachable from start point {list(start)}"
                )

        return {"valid": not errors, "errors": errors, "error_messages": list(errors)}

    @staticmethod
    def _check_matrix(maze_matrix, errors: List[str]) -> Optional[np.ndarray]:
        if maze_matrix is None:
            errors.append("maze matrix is None")
            return None
        if isinstance(maze_matrix, np.ndarray):
            arr = maze_matrix
        else:
            try:
                arr = np.asarray(maze_matrix)
            except Exception as exc:  # noqa: BLE001 - report any conversion failure
                errors.append(f"maze matrix cannot be converted to an array: {exc}")
                return None
        if arr.size == 0:
            errors.append("maze matrix is empty")
            return None
        if arr.dtype.kind not in ("b", "i", "u"):
            errors.append(
                f"incorrect data type {arr.dtype}: maze matrix must contain integer values"
            )
            return None
        if arr.ndim != 2:
            errors.append(f"incorrect shape {arr.shape}: maze matrix must be two-dimensional")
            return None
        invalid = np.unique(arr[(arr != 0) & (arr != 1)])
        if invalid.size > 0:
            errors.append(
                f"maze matrix contains values other than 0 and 1: {invalid.tolist()[:5]}"
            )
            return None
        return arr

    @staticmethod
    def _parse_point(point, name: str, errors: List[str]) -> Optional[Coord]:
        if point is None:
            return None
        try:
            return normalize_point(point, name)
        except (TypeError, ValueError) as exc:
            errors.append(str(exc))
            return None

    @staticmethod
    def _reachable(maze: np.ndarray, start: Coord, end: Coord) -> bool:
        return end in bfs_distances(maze, start)
