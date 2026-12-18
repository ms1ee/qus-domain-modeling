"""Maze format and structure validation."""

from __future__ import annotations

from algorithms.common import PATH, WALL, bfs_distances, parse_point, to_grid


class MazeValidator:
    """Validates maze matrices and optional start/end points.

    Checks performed:
        - matrix is not None, not empty, 2-dimensional and numeric
        - values are only 0 (path) or 1 (wall)
        - start/end points are [row, column] integer pairs inside the maze
        - start/end points are open cells
        - all open cells are connected (or reachable from the start point)
    """

    def __init__(self) -> None:
        self.error_messages: list[str] = []

    def check_matrix(self, maze_matrix):
        """Return (uint8 grid or None, list of error messages)."""
        return to_grid(maze_matrix)

    def validate(self, maze_matrix, start_point=None, end_point=None) -> dict:
        """Validate a maze.

        Returns a dict with keys: valid (bool), error_messages (list[str]),
        message (str).
        """
        self.error_messages = []
        grid, errors = to_grid(maze_matrix)
        if errors:
            self.error_messages.extend(errors)
            return self._result()

        start = None
        end = None
        if start_point is not None:
            start, errors = parse_point(start_point, grid.shape, "start_point")
            self.error_messages.extend(errors)
            if start is not None and grid[start] == WALL:
                self.error_messages.append(f"start_point {list(start)} is a wall")
        if end_point is not None:
            end, errors = parse_point(end_point, grid.shape, "end_point")
            self.error_messages.extend(errors)
            if end is not None and grid[end] == WALL:
                self.error_messages.append(f"end_point {list(end)} is a wall")
        if self.error_messages:
            return self._result()

        open_total = int(_count_open(grid))
        if open_total == 0:
            self.error_messages.append("maze contains no open path cells")
            return self._result()

        if start is not None:
            seed = start
        else:
            first = _first_open(grid)
            seed = first

        reachable = bfs_distances(grid, seed)
        unreachable = open_total - len(reachable)
        if unreachable > 0:
            self.error_messages.append(
                f"maze is disconnected: {unreachable} open cell(s) cannot be reached from {list(seed)}"
            )
        if end is not None and end not in reachable:
            self.error_messages.append(
                f"end_point {list(end)} is not reachable from {list(seed)}"
            )
        return self._result()

    def _result(self) -> dict:
        valid = not self.error_messages
        message = "Maze is valid" if valid else "; ".join(self.error_messages)
        return {
            "valid": valid,
            "error_messages": list(self.error_messages),
            "message": message,
        }


def _count_open(grid) -> int:
    return int((grid == PATH).sum())


def _first_open(grid) -> tuple[int, int]:
    row, col = [int(v) for v in next(zip(*(grid == PATH).nonzero()))]
    return row, col
