"""Maze format and connectivity validation."""
from __future__ import annotations

import numpy as np

from algorithms.common import (
    bfs_distances,
    check_maze_matrix,
    count_components,
    open_grid,
    parse_coordinate,
)


class MazeValidator:
    """Validates maze matrices and optional start/end points.

    Attributes:
        maze_matrix: the validated numpy array (None if invalid input).
    """

    def __init__(self) -> None:
        self.maze_matrix = None

    def validate(self, maze_matrix, start_point=None, end_point=None) -> dict:
        """Validate a maze.

        Returns:
            dict with keys:
                valid (bool): True when no errors were found.
                error_messages (list[str]): human readable error descriptions.
                maze_shape (tuple or None): shape of the maze when parsable.
        """
        errors = []
        self.maze_matrix = None
        arr = None
        shape = None

        try:
            arr = check_maze_matrix(maze_matrix)
            shape = tuple(arr.shape)
        except ValueError as exc:
            errors.append(str(exc))

        if arr is not None:
            allowed = np.isin(arr, [0, 1])
            if not allowed.all():
                bad = np.unique(arr[~allowed])
                preview = bad[:5].tolist()
                errors.append(
                    "maze matrix must contain only 0 (path) and 1 (wall); "
                    f"found invalid values {preview}"
                )
            else:
                self.maze_matrix = arr

                grid = open_grid(arr)
                open_count = sum(sum(1 for v in row if v) for row in grid)
                start = end = None
                if start_point is not None:
                    try:
                        start = parse_coordinate(start_point, "start_point", arr.shape)
                        if not grid[start[0]][start[1]]:
                            errors.append(f"start point {list(start)} is a wall")
                    except ValueError as exc:
                        errors.append(str(exc))
                if end_point is not None:
                    try:
                        end = parse_coordinate(end_point, "end_point", arr.shape)
                        if not grid[end[0]][end[1]]:
                            errors.append(f"end point {list(end)} is a wall")
                    except ValueError as exc:
                        errors.append(str(exc))

                if open_count == 0:
                    errors.append("maze contains no open path cells")
                else:
                    regions = count_components(grid)
                    if regions > 1:
                        errors.append(
                            f"maze is disconnected: found {regions} separate open regions"
                        )
                    if start is not None and end is not None and not errors:
                        reachable = bfs_distances(grid, start)
                        if end not in reachable:
                            errors.append(
                                f"no path exists between start {list(start)} and end {list(end)}"
                            )

        return {
            "valid": len(errors) == 0,
            "error_messages": errors,
            "maze_shape": shape,
        }
