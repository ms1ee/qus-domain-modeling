"""Maze format, value-range, and connectivity validation."""

from typing import List, Optional

import numpy as np

from algorithms.common import check_in_bounds, parse_point, reachable_cells


class MazeValidator:
    """Validates maze matrices and optional start/end points."""

    def __init__(self, check_connectivity: bool = True) -> None:
        self.check_connectivity: bool = check_connectivity

    def check_format(self, maze_matrix) -> List[str]:
        """Return a list of format error descriptions (empty if format is valid)."""
        if maze_matrix is None:
            return ["maze_matrix is None"]
        if not isinstance(maze_matrix, np.ndarray):
            return [f"maze_matrix must be a numpy.ndarray, got {type(maze_matrix).__name__}"]
        if maze_matrix.size == 0:
            return ["maze_matrix is empty"]
        if maze_matrix.ndim != 2:
            return [f"maze_matrix must be 2-dimensional, got shape {maze_matrix.shape}"]
        errors: List[str] = []
        dtype = maze_matrix.dtype
        if dtype != np.uint8:
            errors.append(f"incorrect data type {dtype}, expected uint8")
        if not (np.issubdtype(dtype, np.integer) or np.issubdtype(dtype, np.floating)):
            errors.append("maze_matrix contains non-numeric data")
            return errors
        invalid = ~np.isin(maze_matrix, (0, 1))
        if invalid.any():
            count = int(np.sum(invalid))
            sample = np.unique(maze_matrix[invalid])[:5].tolist()
            errors.append(
                f"maze_matrix contains {count} value(s) other than 0 and 1, e.g. {sample}"
            )
        return errors

    def validate(self, maze_matrix, start_point=None, end_point=None) -> dict:
        """Validate format, optional endpoints, and connectivity.

        Returns a dict with keys: valid, is_valid, error_messages, connected.
        """
        errors = self.check_format(maze_matrix)
        connected: Optional[bool] = None
        if not errors:
            maze = maze_matrix
            start = self._check_point(start_point, "start_point", maze, errors)
            end = self._check_point(end_point, "end_point", maze, errors)

            open_cells = np.argwhere(maze == 0)
            if len(open_cells) == 0:
                errors.append("maze contains no open paths (all cells are walls)")
            else:
                origin = start if start is not None else (
                    int(open_cells[0][0]), int(open_cells[0][1])
                )
                reach = reachable_cells(maze, origin)
                connected = len(reach) == len(open_cells)
                if self.check_connectivity and not connected:
                    errors.append(
                        f"maze is not fully connected: {len(reach)} of {len(open_cells)} "
                        f"open cells are reachable from {list(origin)}"
                    )
                if start is not None and end is not None and end not in reach:
                    errors.append(
                        f"end_point {list(end)} is not reachable from start_point {list(start)}"
                    )
        valid = not errors
        return {
            "valid": valid,
            "is_valid": valid,
            "error_messages": errors,
            "connected": connected,
        }

    @staticmethod
    def _check_point(point, name: str, maze: np.ndarray, errors: List[str]):
        if point is None:
            return None
        try:
            parsed = parse_point(point, name)
            check_in_bounds(parsed, maze.shape, name)
        except (TypeError, ValueError) as exc:
            errors.append(str(exc))
            return None
        if maze[parsed] != 0:
            errors.append(f"{name} {list(parsed)} is a wall")
            return None
        return parsed
