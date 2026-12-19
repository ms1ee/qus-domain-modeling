"""Maze format and solvability validation."""

from __future__ import annotations

import numpy as np

from algorithms.common import PATH_VALUE, bfs_distances, parse_point


class MazeValidator:
    """Validate maze matrices and optional start/end endpoints."""

    def validate(self, maze_matrix, start_point=None, end_point=None):
        """Validate a maze.

        Returns a dict with keys:
            valid (bool): True when no errors were found.
            error_messages (list[str]): descriptions of every detected error.
        """
        errors = []
        maze = None

        if maze_matrix is None:
            errors.append("maze_matrix is None; a maze matrix is required")
        elif not isinstance(maze_matrix, np.ndarray):
            errors.append(
                "incorrect data type: maze_matrix must be a numpy.ndarray, "
                f"got {type(maze_matrix).__name__}"
            )
        elif maze_matrix.size == 0:
            errors.append("maze_matrix is empty")
        else:
            structure_ok = True
            if maze_matrix.ndim != 2:
                errors.append(
                    f"incorrect shape: expected a 2-dimensional matrix, got shape {maze_matrix.shape}"
                )
                structure_ok = False
            if not np.issubdtype(maze_matrix.dtype, np.integer):
                errors.append(
                    f"incorrect data type: expected an integer matrix, got dtype {maze_matrix.dtype}"
                )
                structure_ok = False
            if structure_ok:
                invalid = (maze_matrix != 0) & (maze_matrix != 1)
                if np.any(invalid):
                    sample = np.unique(maze_matrix[invalid])[:5].tolist()
                    errors.append(
                        f"invalid values: maze contains values other than 0 and 1 (e.g. {sample})"
                    )
                else:
                    maze = maze_matrix

        start = None
        end = None
        if maze is not None:
            if start_point is not None:
                try:
                    start = parse_point(start_point, maze.shape, "start_point")
                    if maze[start] != PATH_VALUE:
                        errors.append(f"start_point {list(start)} is a wall")
                        start = None
                except ValueError as exc:
                    errors.append(f"invalid start_point: {exc}")
            if end_point is not None:
                try:
                    end = parse_point(end_point, maze.shape, "end_point")
                    if maze[end] != PATH_VALUE:
                        errors.append(f"end_point {list(end)} is a wall")
                        end = None
                except ValueError as exc:
                    errors.append(f"invalid end_point: {exc}")
            if start is not None and end is not None:
                dist, _ = bfs_distances(maze, start)
                if end not in dist:
                    errors.append(
                        f"maze is not solvable: end_point {list(end)} is not reachable "
                        f"from start_point {list(start)}"
                    )

        return {"valid": len(errors) == 0, "error_messages": errors}
