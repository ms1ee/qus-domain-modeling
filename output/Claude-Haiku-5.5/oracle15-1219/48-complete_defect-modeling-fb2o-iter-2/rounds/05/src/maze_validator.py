"""Maze format validation, connectivity analysis and coordinate helpers.

Maze convention: a 2-D array where 0 is a passage and 1 is a wall.
Coordinates are always [row, column].
"""

from collections import deque
from numbers import Real
from typing import Any, Dict, List, Optional, Tuple

import numpy as np

Coord = Tuple[int, int]
DIRECTIONS: Tuple[Coord, ...] = ((-1, 0), (0, 1), (1, 0), (0, -1))


def parse_point(point: Any, name: str = "point") -> Coord:
    """Convert a [row, column] value into a tuple of Python ints.

    Raises TypeError or ValueError with a descriptive message on bad input.
    """
    if point is None:
        raise ValueError(f"{name} must not be None")
    if isinstance(point, (str, bytes, dict)):
        raise TypeError(f"{name} must be a [row, column] list, tuple or numpy array")
    try:
        values = list(point)
    except TypeError as exc:
        raise TypeError(f"{name} must be a [row, column] list, tuple or numpy array") from exc
    if len(values) != 2:
        raise ValueError(f"{name} must contain exactly two values [row, column], got {len(values)}")
    result = []
    for value in values:
        if isinstance(value, (bool, np.bool_)) or not isinstance(value, (int, np.integer)):
            raise TypeError(f"{name} coordinates must be integers, got {value!r}")
        result.append(int(value))
    return result[0], result[1]


def open_neighbors(maze: np.ndarray, coord: Coord) -> List[Coord]:
    """Return the 4-connected passage neighbours of a cell."""
    rows, cols = maze.shape
    r, c = coord
    result: List[Coord] = []
    for dr, dc in DIRECTIONS:
        nr, nc = r + dr, c + dc
        if 0 <= nr < rows and 0 <= nc < cols and maze[nr, nc] == 0:
            result.append((nr, nc))
    return result


def _flood_fill(maze: np.ndarray, start: Coord, seen: np.ndarray) -> int:
    """Mark every passage cell reachable from start and return the count."""
    queue = deque([start])
    seen[start] = True
    count = 0
    while queue:
        current = queue.popleft()
        count += 1
        for neighbour in open_neighbors(maze, current):
            if not seen[neighbour]:
                seen[neighbour] = True
                queue.append(neighbour)
    return count


def count_components(maze: np.ndarray) -> int:
    """Return the number of connected passage regions in a maze."""
    maze = np.asarray(maze)
    seen = np.zeros(maze.shape, dtype=bool)
    components = 0
    for r, c in np.argwhere(maze == 0):
        cell = (int(r), int(c))
        if seen[cell]:
            continue
        _flood_fill(maze, cell, seen)
        components += 1
    return components


def is_connected(maze: np.ndarray) -> bool:
    """Return True when all passage cells form exactly one region."""
    return count_components(maze) == 1


class MazeValidator:
    """Validates maze matrices, coordinates and connectivity.

    ``valid`` reflects the matrix format (numpy.ndarray input with an integer
    or bool dtype, 2-D shape, values 0/1), strict-mode checks, and out-of-bounds
    points. Points on walls, connectivity of the whole maze and reachability
    between start and end are path-solvability findings and are reported as
    warnings.
    """

    def __init__(self, strict_mode: bool = False) -> None:
        self.strict_mode = strict_mode

    @staticmethod
    def _is_real_number(value: Any) -> bool:
        if isinstance(value, (str, bytes)) or value is None:
            return False
        return isinstance(value, (Real, np.number, np.bool_)) and not (
            isinstance(value, (float, np.floating)) and np.isnan(value)
        )

    def check_matrix(self, maze_matrix: Any) -> Tuple[Optional[np.ndarray], List[str]]:
        """Check the format of a maze matrix.

        Accepts numpy.ndarray or list/tuple input (lists are converted).
        Returns (uint8 matrix or None, list of error messages).
        """
        if maze_matrix is None:
            return None, ["maze matrix is None; expected a 2-D numpy.ndarray"]
        if not isinstance(maze_matrix, (np.ndarray, list, tuple)):
            return None, [
                f"maze matrix must be a numpy.ndarray or list, got {type(maze_matrix).__name__}"
            ]
        try:
            arr = np.asarray(maze_matrix)
        except (ValueError, TypeError) as exc:
            return None, [f"maze matrix cannot be converted to an array: {exc}"]
        if arr.size == 0:
            return None, ["maze matrix is empty"]
        if arr.ndim != 2:
            return None, [f"maze matrix must be 2-dimensional, got {arr.ndim} dimension(s)"]

        if arr.dtype == object:
            flat = arr.ravel().tolist()
            if not all(self._is_real_number(v) for v in flat):
                bad = [v for v in flat if not self._is_real_number(v)][:5]
                return None, [f"maze matrix contains non-numeric values: {bad}"]
            try:
                arr = np.asarray(flat, dtype=np.float64).reshape(arr.shape)
            except (ValueError, TypeError) as exc:
                return None, [f"maze matrix contains non-numeric values: {exc}"]

        if not (arr.dtype == np.bool_ or np.issubdtype(arr.dtype, np.integer)
                or np.issubdtype(arr.dtype, np.floating)):
            return None, [f"maze matrix must contain numeric values, got dtype {arr.dtype}"]
        invalid = ~np.isin(arr, [0, 1])
        if np.any(invalid):
            bad_values = np.unique(arr[invalid])[:5].tolist()
            return None, [
                "maze values must be 0 (passage) or 1 (wall); "
                f"invalid values found: {bad_values}"
            ]
        return arr.astype(np.uint8), []

    def check_points(self, maze: np.ndarray, start: Optional[Coord],
                     end: Optional[Coord]) -> List[str]:
        """Return out-of-bounds problems for the given points (blocking)."""
        errors: List[str] = []
        rows, cols = maze.shape
        for name, point in (("start_point", start), ("end_point", end)):
            if point is None:
                continue
            r, c = point
            if not (0 <= r < rows and 0 <= c < cols):
                errors.append(
                    f"{name} {[r, c]} is out of bounds for maze of shape {rows}x{cols}"
                )
        return errors

    def validate(self, maze_matrix: Any, start_point: Any = None,
                 end_point: Any = None) -> Dict[str, Any]:
        """Validate a maze and optional start/end points.

        Returns a dict with keys:
          valid (bool)           - matrix format, value range and point bounds passed
          errors (list[str])     - blocking errors
          error_messages (list)  - same as errors
          warnings (list[str])   - non-blocking findings (wall points, connectivity)
          connected (bool)       - True when all passage cells form one region
        """
        errors: List[str] = []
        warnings: List[str] = []
        connected: Optional[bool] = None
        try:
            if isinstance(maze_matrix, np.ndarray) and np.issubdtype(maze_matrix.dtype, np.floating):
                errors.append(
                    "maze matrix must have an integer dtype (uint8 expected), "
                    f"got {maze_matrix.dtype}"
                )
                maze = None
            else:
                maze, format_errors = self.check_matrix(maze_matrix)
                errors.extend(format_errors)
            if maze is not None:
                start = None
                end = None
                if start_point is not None:
                    try:
                        start = parse_point(start_point, "start_point")
                    except (TypeError, ValueError) as exc:
                        errors.append(str(exc))
                if end_point is not None:
                    try:
                        end = parse_point(end_point, "end_point")
                    except (TypeError, ValueError) as exc:
                        errors.append(str(exc))
                errors.extend(self.check_points(maze, start, end))

                for name, point in (("start_point", start), ("end_point", end)):
                    if point is None or self.check_points(maze, point, None):
                        continue
                    if maze[point] != 0:
                        warnings.append(f"{name} {list(point)} lies on a wall")

                if self.strict_mode:
                    if maze.shape[0] < 3 or maze.shape[1] < 3:
                        errors.append("strict mode requires at least a 3x3 maze")
                    else:
                        border_open = (
                            np.any(maze[0, :] == 0) or np.any(maze[-1, :] == 0)
                            or np.any(maze[:, 0] == 0) or np.any(maze[:, -1] == 0)
                        )
                        if border_open:
                            errors.append("strict mode requires a solid wall border")

                if not np.any(maze == 0):
                    warnings.append("maze contains no passage cells")
                    connected = False
                else:
                    components = count_components(maze)
                    connected = components == 1
                    if components > 1:
                        warnings.append(
                            f"maze is disconnected: {components} separate passage regions found"
                        )
                    if (start is not None and end is not None
                            and not self.check_points(maze, start, end)
                            and maze[start] == 0 and maze[end] == 0):
                        seen = np.zeros(maze.shape, dtype=bool)
                        _flood_fill(maze, start, seen)
                        if not seen[end]:
                            warnings.append(
                                "start and end are not connected; no path exists between them"
                            )
        except Exception as exc:  # defensive: validation must never crash
            errors.append(f"unexpected validation failure: {exc}")
        return {
            "valid": not errors,
            "errors": list(errors),
            "error_messages": list(errors),
            "warnings": list(warnings),
            "connected": connected,
        }
