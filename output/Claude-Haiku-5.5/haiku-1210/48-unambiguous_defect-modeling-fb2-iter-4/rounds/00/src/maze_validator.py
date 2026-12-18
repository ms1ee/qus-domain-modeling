"""Maze validation: format, endpoints and connectivity checks."""
from __future__ import annotations

from typing import Any, Dict, List, Optional

import numpy as np

from common import OPEN, WALL, bfs_distances, count_regions, parse_point, validate_maze_matrix
from utils.data_manager import DataManager


class MazeValidator:
    """Validates maze matrices and optional start/end points."""

    def __init__(self):
        self.connectivity_check = True

    def validate(self, maze_matrix, start_point=None, end_point=None) -> Dict[str, Any]:
        """Validate a maze.

        Returns:
            dict with keys: valid (bool), error_messages (list of str),
            open_cells (int), regions (int).
        """
        try:
            maze = validate_maze_matrix(maze_matrix)
        except ValueError as exc:
            return self._result(False, [str(exc)])

        errors: List[str] = []
        start = None
        end = None

        if start_point is not None:
            try:
                start = parse_point(start_point, maze.shape, "start point")
                if maze[start] == WALL:
                    errors.append(f"start point {list(start)} is a wall")
            except ValueError as exc:
                errors.append(str(exc))
                start = None

        if end_point is not None:
            try:
                end = parse_point(end_point, maze.shape, "end point")
                if maze[end] == WALL:
                    errors.append(f"end point {list(end)} is a wall")
            except ValueError as exc:
                errors.append(str(exc))
                end = None

        open_cells = int(np.count_nonzero(maze == OPEN))
        regions = count_regions(maze)
        if open_cells == 0:
            errors.append("maze contains no open path cells")
        else:
            if self.connectivity_check and regions > 1:
                errors.append(
                    f"maze is disconnected: open cells form {regions} separate regions"
                )
            if start is not None and end is not None and maze[start] == OPEN and maze[end] == OPEN:
                dist = bfs_distances(maze, start)
                if dist[end] < 0:
                    errors.append("end point is not reachable from start point")

        return self._result(not errors, errors, open_cells=open_cells, regions=regions)

    def validate_file(self, load_path: str, start_point=None, end_point=None) -> Dict[str, Any]:
        """Load a .npy maze file and validate it.

        Returns the same structure as validate().
        """
        loaded = DataManager().load(load_path)
        if not loaded["success"]:
            return self._result(False, [loaded["error"]])
        return self.validate(loaded["maze_matrix"], start_point, end_point)

    @staticmethod
    def _result(valid: bool, errors: List[str], open_cells: Optional[int] = None,
                regions: Optional[int] = None) -> Dict[str, Any]:
        return {
            "valid": bool(valid),
            "error_messages": list(errors),
            "open_cells": open_cells,
            "regions": regions,
        }
