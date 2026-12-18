"""Maze matrix and endpoint validation."""

from typing import Dict, List, Optional

import numpy as np

from algorithms.common import (
    PASSAGE,
    count_components,
    parse_point,
    prepare_maze,
    reachable,
)


class MazeValidator:
    """Validates maze data type, value range, endpoints and connectivity."""

    check_value_range = True

    def validate(self, maze_matrix, start_point=None, end_point=None) -> Dict[str, object]:
        """Return {'valid': bool, 'errors': [...], 'error_messages': [...]}."""
        errors: List[str] = []
        maze = self._check_matrix(maze_matrix, errors)
        if maze is not None:
            start = self._check_point(maze, start_point, "start_point", errors)
            end = self._check_point(maze, end_point, "end_point", errors)

            components = count_components(maze)
            if components == 0:
                errors.append("maze has no passable cells")
            elif components > 1:
                errors.append(
                    f"maze is disconnected: found {components} separate open regions")

            if start is not None and end is not None and not reachable(maze, start, end):
                errors.append(
                    f"end point {list(end)} cannot be reached from start point {list(start)}")

        return {"valid": not errors, "errors": errors, "error_messages": list(errors)}

    @staticmethod
    def _check_matrix(maze_matrix, errors: List[str]) -> Optional[np.ndarray]:
        if maze_matrix is None:
            errors.append("maze matrix must not be None")
            return None
        try:
            raw = np.asarray(maze_matrix)
        except (ValueError, TypeError) as exc:
            errors.append(f"maze matrix cannot be converted to an array: {exc}")
            return None
        if raw.dtype.kind not in "biu":
            errors.append(
                f"incorrect data type: maze matrix must have an integer dtype with values "
                f"0 and 1, got dtype '{raw.dtype}'")
            return None
        try:
            return prepare_maze(raw)
        except (TypeError, ValueError) as exc:
            errors.append(str(exc))
            return None

    @staticmethod
    def _check_point(maze: np.ndarray, point, name: str, errors: List[str]):
        if point is None:
            return None
        try:
            coord = parse_point(point, name)
        except (TypeError, ValueError) as exc:
            errors.append(str(exc))
            return None
        rows, cols = maze.shape
        if not (0 <= coord[0] < rows and 0 <= coord[1] < cols):
            errors.append(
                f"{name} {list(coord)} is out of bounds for a {rows}x{cols} maze")
            return None
        if maze[coord] != PASSAGE:
            errors.append(f"{name} {list(coord)} is a wall")
            return None
        return coord
