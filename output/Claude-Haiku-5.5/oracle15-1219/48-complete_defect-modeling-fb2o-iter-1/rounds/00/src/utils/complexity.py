"""Maze complexity evaluation: path length, branch points, dead ends and score."""

from algorithms.search_common import (
    get_open_neighbors,
    validate_maze_array,
)
from config import (
    COMPLEXITY_BRANCH_NORMALIZER,
    COMPLEXITY_DEAD_END_NORMALIZER,
    COMPLEXITY_PATH_NORMALIZER,
    COMPLEXITY_WEIGHTS,
    DIFFICULTY_MAX_LABEL,
    DIFFICULTY_THRESHOLDS,
    MAZE_PATH_VALUE,
)
from path_finder import PathFinder


class ComplexityEvaluator:
    """Score how hard a maze is to navigate.

    Attributes:
        scoring_weights: weights for path length, branch points and dead ends.
    """

    def __init__(self, scoring_weights=None):
        self.scoring_weights = dict(COMPLEXITY_WEIGHTS)
        if scoring_weights is not None:
            if not isinstance(scoring_weights, dict):
                raise TypeError("scoring_weights must be a dict")
            for key, value in scoring_weights.items():
                if key not in self.scoring_weights:
                    raise ValueError(f"Unknown scoring weight {key!r}")
                if not isinstance(value, (int, float)) or value < 0:
                    raise ValueError(f"Weight {key!r} must be a non-negative number")
                self.scoring_weights[key] = float(value)
        self._path_finder = PathFinder()

    def evaluate(self, maze_matrix, start_point=None, end_point=None):
        """Evaluate a maze.

        If start/end are omitted, the first and last open cells in row-major order
        are used.

        Returns:
            dict with success, complexity_score (0-100), path_length, branch_point_count,
            dead_end_count, difficulty_level and solvable (bool); on failure
            success is False with an ``error`` message.
        """
        try:
            maze = validate_maze_array(maze_matrix)
        except (TypeError, ValueError) as exc:
            return {"success": False, "error": str(exc)}

        open_cells = [
            (r, c)
            for r in range(maze.shape[0])
            for c in range(maze.shape[1])
            if maze[r, c] == MAZE_PATH_VALUE
        ]
        if not open_cells:
            return {"success": False, "error": "Maze has no open cells to evaluate"}

        start = start_point if start_point is not None else list(open_cells[0])
        end = end_point if end_point is not None else list(open_cells[-1])
        search = self._path_finder.solve("bfs", maze, start, end)
        if not search["success"]:
            return {"success": False, "error": search.get("error", "Search failed")}

        solvable = search["found_solution"]
        path_length = search["path_length"] if solvable else 0

        branch_points = 0
        dead_ends = 0
        for pos in open_cells:
            degree = len(get_open_neighbors(maze, pos))
            if degree >= 3:
                branch_points += 1
            elif degree == 1:
                dead_ends += 1

        score = self._score(maze, len(open_cells), path_length, branch_points, dead_ends)
        if not solvable:
            difficulty = "Unsolvable"
        else:
            difficulty = DIFFICULTY_MAX_LABEL
            for limit, label in DIFFICULTY_THRESHOLDS:
                if score < limit:
                    difficulty = label
                    break

        return {
            "success": True,
            "complexity_score": float(score),
            "path_length": int(path_length),
            "branch_point_count": int(branch_points),
            "dead_end_count": int(dead_ends),
            "difficulty_level": difficulty,
            "solvable": bool(solvable),
        }

    def _score(self, maze, open_count, path_length, branch_points, dead_ends):
        weights = self.scoring_weights
        total_weight = sum(weights.values())
        if total_weight <= 0 or open_count <= 0:
            return 0.0
        path_ratio = min(1.0, (path_length / open_count) / COMPLEXITY_PATH_NORMALIZER)
        branch_ratio = min(1.0, (branch_points / open_count) / COMPLEXITY_BRANCH_NORMALIZER)
        dead_ratio = min(1.0, (dead_ends / open_count) / COMPLEXITY_DEAD_END_NORMALIZER)
        weighted = (
            weights["path_length"] * path_ratio
            + weights["branch_points"] * branch_ratio
            + weights["dead_ends"] * dead_ratio
        )
        return 100.0 * weighted / total_weight
