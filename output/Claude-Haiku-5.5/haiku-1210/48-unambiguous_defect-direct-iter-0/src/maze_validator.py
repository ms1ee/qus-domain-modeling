"""Maze validation: format checks, point checks and connectivity checks."""

import numpy as np

from algorithms.common import (
    bfs_distances,
    check_maze_matrix,
    open_cells_connected,
    to_open_point,
)
from config import PATH


class MazeValidator:
    """Validate maze matrices and optional start/end points."""

    def validate(self, maze_matrix, start_point=None, end_point=None):
        """Validate a maze.

        Args:
            maze_matrix: numpy.ndarray or nested list (0 = path, 1 = wall).
            start_point: Optional [row, col] start point.
            end_point: Optional [row, col] end point.

        Returns:
            dict with keys:
                valid (bool), errors (list[str]), message (str),
                shape (list or None), open_cells (int or None).
            If start_point and end_point are both given, reachability between them
            is verified; otherwise all open cells must form one connected region.
        """
        try:
            maze = check_maze_matrix(maze_matrix)
        except ValueError as exc:
            return {
                "valid": False,
                "errors": [str(exc)],
                "message": f"Invalid maze: {exc}",
                "shape": None,
                "open_cells": None,
            }

        errors = []
        open_count = int(np.count_nonzero(maze == PATH))
        if open_count == 0:
            errors.append("Maze contains no open path cells")

        start = None
        end = None
        if start_point is not None:
            try:
                start = to_open_point(maze, start_point, "start_point")
            except ValueError as exc:
                errors.append(str(exc))
        if end_point is not None:
            try:
                end = to_open_point(maze, end_point, "end_point")
            except ValueError as exc:
                errors.append(str(exc))

        if open_count > 0:
            if start_point is None and end_point is None:
                if not open_cells_connected(maze):
                    errors.append("Maze is disconnected: open cells form multiple separate regions")
            elif start is not None and end is not None:
                dist = bfs_distances(maze, start)
                if dist[end] < 0:
                    errors.append(
                        "No path exists between start_point and end_point (maze is disconnected)"
                    )

        valid = not errors
        message = "Maze is valid" if valid else "; ".join(errors)
        return {
            "valid": valid,
            "errors": errors,
            "message": message,
            "shape": [int(maze.shape[0]), int(maze.shape[1])],
            "open_cells": open_count,
        }
