"""Maze validation: matrix format, value range, points and connectivity."""

from __future__ import annotations

from typing import Dict, List, Optional, Tuple

import numpy as np

from algorithms.common import normalize_point, reachable_cells, to_open_mask
from config import PATH_VALUE


class MazeValidator:
    """Validate maze matrices and optional start/end points.

    Attributes:
        check_connectivity: Default for whether validate() checks that end is
            reachable from start when both are supplied.
    """

    def __init__(self) -> None:
        self.check_connectivity = True

    def validate(
        self,
        maze_matrix,
        start_point=None,
        end_point=None,
        check_connectivity: Optional[bool] = None,
    ) -> Dict:
        """Validate a maze and optional points.

        Returns:
            dict with keys:
                valid (bool): True when there are no errors.
                error_messages (list[str]): Clear descriptions of every problem found.
        """
        errors: List[str] = []
        do_connectivity = self.check_connectivity if check_connectivity is None else check_connectivity

        grid = self._check_matrix(maze_matrix, errors)

        start: Optional[Tuple[int, int]] = None
        end: Optional[Tuple[int, int]] = None
        if start_point is not None:
            start = self._check_point("start_point", start_point, grid, errors)
        if end_point is not None:
            end = self._check_point("end_point", end_point, grid, errors)

        if (
            do_connectivity
            and grid is not None
            and start is not None
            and end is not None
            and not errors
        ):
            if not self.is_connected(grid, start, end):
                errors.append(
                    f"No path exists between start_point {list(start)} and end_point {list(end)}; "
                    "the maze is disconnected"
                )

        return {"valid": not errors, "error_messages": errors}

    def is_connected(self, maze_matrix, start_point, end_point) -> bool:
        """Return True if end_point is reachable from start_point through open cells."""
        mask = to_open_mask(maze_matrix)
        start = normalize_point(start_point, "start_point")
        end = normalize_point(end_point, "end_point")
        return end in reachable_cells(mask, start)

    @staticmethod
    def _check_matrix(maze_matrix, errors: List[str]) -> Optional[np.ndarray]:
        """Check matrix format and value range; return the array when usable."""
        if maze_matrix is None:
            errors.append("Maze matrix is None; a two-dimensional numpy array is required")
            return None
        if isinstance(maze_matrix, (str, bytes)):
            errors.append("Maze matrix must be a numpy array or nested list, not a string")
            return None
        try:
            arr = np.asarray(maze_matrix)
        except Exception as exc:  # pragma: no cover - defensive
            errors.append(f"Maze matrix could not be converted to an array: {exc}")
            return None

        if arr.dtype == object:
            errors.append("Maze matrix contains non-numeric or ragged data (object dtype)")
            return None
        if arr.size == 0:
            errors.append("Maze matrix is empty")
            return None
        if arr.ndim != 2:
            errors.append(f"Maze matrix must be two-dimensional, got {arr.ndim} dimension(s)")
            return None
        if arr.dtype.kind not in "biuf":
            errors.append(f"Maze matrix contains non-numeric values (dtype {arr.dtype})")
            return None

        invalid = ~((arr == 0) | (arr == 1))
        if np.any(invalid):
            sample = np.unique(arr[invalid])[:5].tolist()
            errors.append(
                f"Maze matrix values must be 0 (path) or 1 (wall); found invalid values such as {sample}"
            )
            return None
        return arr

    @staticmethod
    def _check_point(
        name: str, point, grid: Optional[np.ndarray], errors: List[str]
    ) -> Optional[Tuple[int, int]]:
        """Check that a point is a valid, in-bounds, open coordinate."""
        try:
            r, c = normalize_point(point, name)
        except ValueError as exc:
            errors.append(str(exc))
            return None

        if grid is None:
            return (r, c)

        rows, cols = grid.shape
        if not (0 <= r < rows and 0 <= c < cols):
            errors.append(
                f"{name} {[r, c]} is out of bounds for maze of shape {rows}x{cols}"
            )
            return None
        if grid[r, c] != PATH_VALUE:
            errors.append(f"{name} {[r, c]} is a wall cell (value 1); it must be a path cell (value 0)")
            return None
        return (r, c)
