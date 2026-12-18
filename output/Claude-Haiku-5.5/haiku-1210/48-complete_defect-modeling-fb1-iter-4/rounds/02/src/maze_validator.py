"""Maze format, bounds and connectivity validation."""

import numpy as np

from algorithms.common import (
    bfs_distances,
    count_components,
    ensure_maze_array,
    in_bounds,
    normalize_point,
    OPEN,
    WALL,
)


class MazeValidator:
    """Validates maze matrices and optional start/end points."""

    def __init__(self):
        self.valid_range = (0, 1)

    def validate(self, maze_matrix, start_point=None, end_point=None):
        """Validate a maze.

        Returns:
            dict with valid (bool), error_messages (list of str) and message (str).
        """
        try:
            maze = ensure_maze_array(maze_matrix)
        except (TypeError, ValueError) as exc:
            return self._result([str(exc)])

        errors = []
        grid = maze.tolist()
        open_count = int(np.count_nonzero(maze == OPEN))
        if open_count == 0:
            errors.append("maze contains no open cells")
        else:
            components = count_components(grid)
            if components > 1:
                errors.append(
                    f"maze is disconnected: open cells form {components} separate regions"
                )

        start_coord = None
        end_coord = None
        for name, point in (("start point", start_point), ("end point", end_point)):
            if point is None:
                continue
            try:
                coord = normalize_point(point, name)
            except (TypeError, ValueError) as exc:
                errors.append(str(exc))
                continue
            if not in_bounds(maze.shape, coord):
                errors.append(f"{name} {list(coord)} is out of bounds for maze shape {maze.shape}")
            elif maze[coord] == WALL:
                errors.append(f"{name} {list(coord)} is a wall")
            elif name == "start point":
                start_coord = coord
            else:
                end_coord = coord

        if start_coord is not None and end_coord is not None:
            distances = bfs_distances(grid, start_coord)
            if end_coord not in distances:
                errors.append(
                    f"no path exists between start {list(start_coord)} and end {list(end_coord)}"
                )

        return self._result(errors)

    @staticmethod
    def _result(errors):
        return {
            "valid": not errors,
            "error_messages": list(errors),
            "message": "maze is valid" if not errors else "; ".join(errors),
        }
