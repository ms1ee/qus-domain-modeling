"""Maze format and connectivity validation."""

from collections import deque

import numpy as np

from algorithms.common import iter_neighbors, normalize_point


def label_open_regions(open_mask):
    """Label 4-connected open regions. Returns (labels, region_count)."""
    labels = np.zeros(open_mask.shape, dtype=np.int32)
    count = 0
    for row, col in np.argwhere(open_mask):
        row, col = int(row), int(col)
        if labels[row, col]:
            continue
        count += 1
        labels[row, col] = count
        queue = deque([(row, col)])
        while queue:
            node = queue.popleft()
            for neighbor in iter_neighbors(open_mask, node):
                if not labels[neighbor]:
                    labels[neighbor] = count
                    queue.append(neighbor)
    return labels, count


def count_open_regions(open_mask):
    """Return the number of separate open regions in the maze."""
    return label_open_regions(open_mask)[1]


def is_reachable(open_mask, start, end):
    """Return True if end can be reached from start through open cells."""
    if start == end:
        return True
    seen = {start}
    queue = deque([start])
    while queue:
        node = queue.popleft()
        if node == end:
            return True
        for neighbor in iter_neighbors(open_mask, node):
            if neighbor not in seen:
                seen.add(neighbor)
                queue.append(neighbor)
    return False


def _result(errors, **extra):
    result = {"valid": not errors, "error_messages": list(errors)}
    result.update(extra)
    return result


class MazeValidator:
    """Checks maze format, bounds, start/end cells, and connectivity."""

    expected_dtype = "uint8"

    def validate(self, maze_matrix, start_point=None, end_point=None):
        """Validate a maze matrix.

        Returns a dict with:
          valid (bool), error_messages (list[str]), plus is_connected,
          open_regions and reachable where applicable.
        """
        errors = []
        if not isinstance(maze_matrix, np.ndarray):
            return _result([
                f"maze_matrix must be a numpy.ndarray, got {type(maze_matrix).__name__}"
            ])
        if maze_matrix.size == 0:
            return _result(["maze matrix is empty"])
        if maze_matrix.ndim != 2:
            return _result([
                f"incorrect shape {maze_matrix.shape}: maze matrix must be two-dimensional"
            ])
        if maze_matrix.dtype.kind not in ("b", "i", "u", "f"):
            return _result([f"non-numeric data type {maze_matrix.dtype}"])
        if maze_matrix.dtype != np.uint8:
            errors.append(
                f"incorrect data type {maze_matrix.dtype}: expected {self.expected_dtype}"
            )

        invalid_values = [
            value for value in np.unique(maze_matrix).tolist() if value not in (0, 1)
        ]
        if invalid_values:
            return _result(
                errors + [f"maze contains values other than 0 and 1: {invalid_values[:5]}"]
            )

        open_mask = maze_matrix == 0
        if not open_mask.any():
            return _result(
                errors + ["maze has no open (0) cells"],
                is_connected=False, open_regions=0, reachable=None,
                shape=list(maze_matrix.shape),
            )

        start = self._check_point("start_point", start_point, open_mask, errors)
        end = self._check_point("end_point", end_point, open_mask, errors)

        regions = count_open_regions(open_mask)
        if regions > 1:
            errors.append(
                f"maze is disconnected: found {regions} separate open regions"
            )

        reachable = None
        if start is not None and end is not None:
            reachable = is_reachable(open_mask, start, end)
            if not reachable:
                errors.append(
                    f"end point {list(end)} is not reachable from start point {list(start)}"
                )

        return _result(
            errors,
            is_connected=(regions == 1),
            open_regions=regions,
            reachable=reachable,
            shape=list(maze_matrix.shape),
        )

    @staticmethod
    def _check_point(name, point, open_mask, errors):
        if point is None:
            return None
        try:
            coords = normalize_point(point, name)
        except ValueError as exc:
            errors.append(str(exc))
            return None
        rows, cols = open_mask.shape
        if not (0 <= coords[0] < rows and 0 <= coords[1] < cols):
            errors.append(
                f"{name} {list(coords)} is out of bounds for maze shape {(rows, cols)}"
            )
            return None
        if not open_mask[coords]:
            errors.append(f"{name} {list(coords)} is a wall")
            return None
        return coords
