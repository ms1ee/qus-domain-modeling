"""Maze matrix and input validation."""

from typing import Any, Dict, List, Optional, Tuple

import numpy as np

from algorithms.grid_utils import PATH, WALL, bfs_distances, count_components, to_point


class MazeValidator:
    """Validates maze matrices and optional start/end points."""

    def validate(self, maze_matrix: Any, start_point: Any = None, end_point: Any = None,
                 check_connectivity: bool = True) -> Dict[str, Any]:
        """Validate a maze.

        Returns a dict:
            valid (bool): True when no errors were found.
            success (bool): alias of valid.
            errors (list[str]): clear error descriptions.
            message (str): summary message ("maze is valid" or joined errors).
            error_message (str): alias of message ("" when valid).
            error (str | None): first error description, None when valid.
        """
        errors: List[str] = []
        maze = self._coerce_matrix(maze_matrix, errors)
        if maze is None:
            return self._result(errors)

        start: Optional[Tuple[int, int]] = None
        end: Optional[Tuple[int, int]] = None
        if start_point is not None:
            start = self._check_point(maze, start_point, "start_point", errors)
        if end_point is not None:
            end = self._check_point(maze, end_point, "end_point", errors)

        if check_connectivity:
            open_count = int(np.count_nonzero(maze == PATH))
            if open_count == 0:
                errors.append("maze has no open path cells")
            else:
                components = count_components(maze)
                if components > 1:
                    errors.append(
                        f"maze is disconnected: open cells form {components} separate regions"
                    )
                if start is not None and end is not None:
                    reachable = bfs_distances(maze, start)
                    if end not in reachable:
                        errors.append("no path exists between start_point and end_point")

        return self._result(errors)

    @staticmethod
    def _result(errors: List[str]) -> Dict[str, Any]:
        valid = not errors
        message = "maze is valid" if valid else "; ".join(errors)
        return {
            "valid": valid,
            "success": valid,
            "errors": errors,
            "message": message,
            "error_message": "" if valid else message,
            "error": None if valid else errors[0],
        }

    @staticmethod
    def _coerce_matrix(maze_matrix: Any, errors: List[str]) -> Optional[np.ndarray]:
        if maze_matrix is None:
            errors.append("maze matrix is None")
            return None
        if isinstance(maze_matrix, np.ndarray):
            arr = maze_matrix
        elif isinstance(maze_matrix, (list, tuple)):
            if len(maze_matrix) == 0:
                errors.append("maze matrix is empty")
                return None
            if all(isinstance(row, (list, tuple, np.ndarray)) for row in maze_matrix):
                lengths = {len(row) for row in maze_matrix}
                if len(lengths) > 1:
                    errors.append(
                        f"maze matrix rows have inconsistent lengths {sorted(lengths)}"
                    )
                    return None
            try:
                arr = np.array(maze_matrix)
            except (ValueError, TypeError) as exc:
                errors.append(f"maze matrix could not be converted to an array: {exc}")
                return None
        else:
            errors.append(
                f"maze matrix must be numpy.ndarray or list, got {type(maze_matrix).__name__}"
            )
            return None
        if arr.size == 0:
            errors.append("maze matrix is empty")
            return None
        if arr.ndim != 2:
            errors.append(f"maze matrix must be 2-dimensional, got {arr.ndim} dimensions")
            return None
        if arr.dtype == np.bool_:
            arr = arr.astype(np.uint8)
        elif np.issubdtype(arr.dtype, np.floating) or np.issubdtype(arr.dtype, np.complexfloating):
            errors.append(
                f"maze matrix must have an integer data type (uint8 expected), got '{arr.dtype}'"
            )
            return None
        elif not np.issubdtype(arr.dtype, np.integer):
            errors.append(f"maze matrix must contain numeric values, got dtype '{arr.dtype}'")
            return None
        invalid = arr[~np.isin(arr, [0, 1])]
        if invalid.size:
            sample = np.unique(invalid)[:5].tolist()
            errors.append(
                f"maze matrix may only contain 0 (path) and 1 (wall); invalid values {sample}"
            )
            return None
        return arr.astype(np.uint8)

    @staticmethod
    def _check_point(maze: np.ndarray, point: Any, name: str,
                     errors: List[str]) -> Optional[Tuple[int, int]]:
        try:
            r, c = to_point(point, name)
        except (TypeError, ValueError) as exc:
            errors.append(str(exc))
            return None
        rows, cols = maze.shape
        if not (0 <= r < rows and 0 <= c < cols):
            errors.append(f"{name} {[r, c]} is out of bounds for maze shape {maze.shape}")
            return None
        if maze[r, c] == WALL:
            errors.append(f"{name} {[r, c]} is a wall")
            return None
        return r, c
