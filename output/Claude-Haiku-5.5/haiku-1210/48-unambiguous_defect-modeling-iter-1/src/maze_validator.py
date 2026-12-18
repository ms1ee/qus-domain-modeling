"""Maze validation: format, bounds, endpoints and connectivity checks."""

from __future__ import annotations

from typing import Any, Dict, List, Optional

from algorithms.common import (
    bfs_distances,
    count_components,
    normalize_maze,
    normalize_point,
)

__all__ = ["MazeValidator", "normalize_maze"]


class MazeValidator:
    """Validates maze matrices and optional endpoints."""

    def validate(self, maze_matrix, start_point=None, end_point=None) -> Dict[str, Any]:
        """Validate a maze.

        Returns:
            dict with ``valid`` (bool), ``errors`` (list of messages),
            ``error_messages`` (same list) and the normalized ``start_point`` / ``end_point``.
        """
        errors: List[str] = []
        start: Optional[List[int]] = None
        end: Optional[List[int]] = None
        arr = None
        try:
            arr = normalize_maze(maze_matrix)
        except ValueError as exc:
            errors.append(str(exc))

        if arr is not None:
            shape = arr.shape
            grid = arr.tolist()
            components, _ = count_components(grid)
            if components == 0:
                errors.append("maze has no open (path) cells")
            elif components > 1:
                errors.append(
                    f"maze is disconnected: found {components} separate open regions"
                )

            if start_point is not None:
                try:
                    start = normalize_point(start_point, shape, "start_point")
                    if arr[start[0], start[1]] != 0:
                        errors.append(f"start_point {start} is a wall cell")
                except ValueError as exc:
                    errors.append(str(exc))
                    start = None

            if end_point is not None:
                try:
                    end = normalize_point(end_point, shape, "end_point")
                    if arr[end[0], end[1]] != 0:
                        errors.append(f"end_point {end} is a wall cell")
                except ValueError as exc:
                    errors.append(str(exc))
                    end = None

            if start is not None and end is not None and arr[start[0], start[1]] == 0 \
                    and arr[end[0], end[1]] == 0:
                reachable = bfs_distances(grid, (start[0], start[1]))
                if (end[0], end[1]) not in reachable:
                    errors.append(
                        f"no path exists between start_point {start} and end_point {end}"
                    )

        return {
            "valid": not errors,
            "errors": errors,
            "error_messages": list(errors),
            "start_point": start,
            "end_point": end,
        }
