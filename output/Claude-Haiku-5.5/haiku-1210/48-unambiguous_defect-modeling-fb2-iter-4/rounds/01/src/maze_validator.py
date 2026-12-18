"""Maze validation: format, endpoints and connectivity checks."""
from __future__ import annotations

from typing import Any, Dict, List, Optional, Tuple

import numpy as np

from common import OPEN, WALL, bfs_distances, count_regions, parse_point
from utils.data_manager import DataManager


def check_maze_format(maze_matrix) -> Tuple[Optional[np.ndarray], List[str]]:
    """Strictly check the format of a maze matrix.

    Requirements: a numpy.ndarray, non-empty, 2-dimensional, with an integer
    or boolean dtype, containing only the values 0 (path) and 1 (wall).

    Returns:
        (array_as_uint8 or None, list of error messages).
    """
    if maze_matrix is None:
        return None, ["maze matrix must not be None"]
    if not isinstance(maze_matrix, np.ndarray):
        return None, [
            "maze matrix must be a numpy.ndarray, "
            f"got {type(maze_matrix).__name__}"
        ]
    if maze_matrix.size == 0:
        return None, ["maze matrix is empty"]
    if maze_matrix.ndim != 2:
        return None, [
            f"maze matrix must be 2-dimensional, got {maze_matrix.ndim} dimensions"
        ]
    dtype = maze_matrix.dtype
    if dtype == np.bool_:
        arr = maze_matrix.astype(np.uint8)
    elif np.issubdtype(dtype, np.integer):
        arr = maze_matrix
    elif np.issubdtype(dtype, np.floating):
        return None, [f"maze matrix must have an integer dtype, got {dtype} (non-numeric or float data is not allowed)"]
    else:
        return None, [f"maze matrix contains non-numeric data of dtype {dtype}"]

    values = np.unique(arr)
    if not np.all(np.isin(values, [0, 1])):
        bad = [int(v) for v in values if v not in (0, 1)]
        return None, [f"maze matrix may only contain 0 (path) and 1 (wall); found invalid values {bad[:5]}"]
    return arr.astype(np.uint8), []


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
        maze, format_errors = check_maze_format(maze_matrix)
        if format_errors:
            return self._result(False, format_errors)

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
