"""Maze format and solvability validation."""

from typing import Any, Dict, List

import numpy as np

from config import PATH
from utils.grid import bfs_distances, find_components, normalize_point


class MazeValidator:
    """Checks maze format (type, dtype, shape, values) and connectivity/reachability."""

    def validate(self, maze_matrix: Any, start_point: Any = None, end_point: Any = None) -> Dict[str, Any]:
        errors: List[str] = []
        result: Dict[str, Any] = {
            "valid": False,
            "errors": errors,
            "error_message": "",
            "reachable": None,
            "component_count": None,
            "start_point": None,
            "end_point": None,
        }

        def finish() -> Dict[str, Any]:
            result["error_message"] = "; ".join(errors)
            result["valid"] = not errors
            return result

        if not isinstance(maze_matrix, np.ndarray):
            errors.append(f"maze_matrix must be a numpy.ndarray, got {type(maze_matrix).__name__}")
            return finish()
        if maze_matrix.size == 0:
            errors.append("maze_matrix is empty")
            return finish()
        if maze_matrix.ndim != 2:
            errors.append(f"incorrect shape {maze_matrix.shape}: maze_matrix must be 2-dimensional")
            return finish()
        if maze_matrix.dtype != np.uint8:
            errors.append(f"incorrect data type {maze_matrix.dtype}: expected uint8")
        if maze_matrix.dtype.kind not in "biuf":
            errors.append(f"non-numeric data type {maze_matrix.dtype}")
            return finish()
        values = np.unique(maze_matrix).tolist()
        invalid = [v for v in values if v not in (0, 1)]
        if invalid:
            errors.append(f"matrix contains values other than 0 and 1: {invalid[:10]}")
            return finish()

        maze = maze_matrix
        shape = maze.shape
        start = end = None
        if start_point is not None:
            try:
                start = normalize_point(start_point, shape, "start_point")
                if maze[start[0], start[1]] != PATH:
                    errors.append(f"start point {start} is a wall")
                    start = None
            except ValueError as exc:
                errors.append(str(exc))
        if end_point is not None:
            try:
                end = normalize_point(end_point, shape, "end_point")
                if maze[end[0], end[1]] != PATH:
                    errors.append(f"end point {end} is a wall")
                    end = None
            except ValueError as exc:
                errors.append(str(exc))
        result["start_point"] = start
        result["end_point"] = end

        if int(np.count_nonzero(maze == PATH)) == 0:
            errors.append("maze contains no open paths")
            return finish()

        components = find_components(maze)
        result["component_count"] = len(components)
        if len(components) > 1:
            errors.append(f"maze is disconnected: found {len(components)} separate open regions")

        if start is not None and end is not None:
            reachable = (end[0], end[1]) in bfs_distances(maze, (start[0], start[1]))
            result["reachable"] = reachable
            if not reachable:
                errors.append("end point is not reachable from start point")
        return finish()
