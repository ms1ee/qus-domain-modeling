"""Performance analysis: algorithm comparison and maze complexity evaluation."""

import numpy as np

from config import DEFAULT_ITERATIONS, DIFFICULTY_LEVELS, PASSAGE, SOLVER_ALGORITHMS
from maze_validator import MazeValidator
from path_finder import PathFinder


class PerformanceAnalyzer:
    """Compares pathfinding algorithms and evaluates maze complexity."""

    def __init__(self):
        self._finder = PathFinder()
        self._validator = MazeValidator()

    def compare_algorithms(self, maze_matrix, start_point, end_point, algorithms=None,
                           iterations=DEFAULT_ITERATIONS):
        """Run several pathfinding algorithms repeatedly and compare them.

        Args:
            maze_matrix: 2-D maze matrix.
            start_point: [row, column] start coordinate.
            end_point: [row, column] end coordinate.
            algorithms: List of algorithm names (default: all solvers).
            iterations: Number of timed repetitions per algorithm (>= 1).

        Returns:
            dict: success, error, results (per-algorithm statistics),
            report (formatted text), recommendations (list[str]).
        """
        names, error = self._normalize_algorithms(algorithms)
        if error:
            return self._comparison_failure(error)
        if isinstance(iterations, bool) or not isinstance(iterations, (int, np.integer)) or iterations < 1:
            return self._comparison_failure("iterations must be a positive integer")

        validation = self._validator.validate(maze_matrix, start_point, end_point)
        if not validation["valid"]:
            return self._comparison_failure(validation["error_message"])

        results = {}
        for name in names:
            times, explored, lengths, found = [], [], [], []
            for _ in range(int(iterations)):
                outcome = self._finder.solve(name, maze_matrix, start_point, end_point)
                if not outcome["success"]:
                    return self._comparison_failure(f"{name}: {outcome['error']}")
                times.append(outcome["search_time"])
                explored.append(outcome["explored_nodes_count"])
                lengths.append(outcome["path_length"])
                found.append(outcome["found_solution"])
            results[name] = {
                "found_solution": all(found),
                "average_time": float(np.mean(times)),
                "min_time": float(np.min(times)),
                "max_time": float(np.max(times)),
                "average_explored_nodes": float(np.mean(explored)),
                "path_length": int(lengths[-1]),
                "iterations": int(iterations),
            }

        return {
            "success": True,
            "error": None,
            "results": results,
            "report": self._format_report(results),
            "recommendations": self._recommend(results),
        }

    def evaluate_complexity(self, maze_matrix, start_point=None, end_point=None):
        """Evaluate the complexity of a maze.

        The complexity score (0-100) is a weighted sum of:
          - branch ratio (branch points / open cells), weight 0.3, saturates at 0.30
          - dead-end ratio (dead ends / open cells), weight 0.3, saturates at 0.15
          - length ratio (solution path cells / open cells), weight 0.4, saturates at 0.50

        Branch points are open cells with 3 or more open neighbours; dead ends are
        open cells with exactly one open neighbour. If start/end are omitted, the
        first and last open cells in row-major order are used.

        Returns:
            dict: success, error, complexity_score, difficulty, statistics.
        """
        validation = self._validator.validate(maze_matrix, start_point, end_point)
        if not validation["valid"]:
            return self._complexity_failure(validation["error_message"])

        grid = np.asarray(maze_matrix).astype(np.uint8)
        open_mask = grid == PASSAGE
        open_positions = np.argwhere(open_mask)
        if open_positions.size == 0:
            return self._complexity_failure("maze contains no passages")
        open_count = int(open_mask.sum())

        if start_point is None:
            start_point = [int(open_positions[0][0]), int(open_positions[0][1])]
        if end_point is None:
            end_point = [int(open_positions[-1][0]), int(open_positions[-1][1])]

        padded = np.pad(open_mask.astype(np.int64), 1)
        degree = (
            padded[:-2, 1:-1] + padded[2:, 1:-1] + padded[1:-1, :-2] + padded[1:-1, 2:]
        ) * open_mask
        branch_points = int(np.count_nonzero((degree >= 3) & open_mask))
        dead_ends = int(np.count_nonzero((degree == 1) & open_mask))

        outcome = self._finder.solve("bfs", maze_matrix, start_point, end_point)
        if not outcome["success"]:
            return self._complexity_failure(outcome["error"])
        path_found = bool(outcome["found_solution"])
        path_length = int(outcome["path_length"])

        branch_ratio = branch_points / open_count
        dead_ratio = dead_ends / open_count
        length_ratio = path_length / open_count
        score = 100.0 * (
            0.3 * min(1.0, branch_ratio / 0.30)
            + 0.3 * min(1.0, dead_ratio / 0.15)
            + 0.4 * min(1.0, length_ratio / 0.50)
        )
        score = round(score, 2)

        return {
            "success": True,
            "error": None,
            "complexity_score": score,
            "difficulty": self._difficulty(score),
            "statistics": {
                "path_found": path_found,
                "path_length": path_length,
                "branch_points": branch_points,
                "dead_ends": dead_ends,
                "open_cells": open_count,
                "wall_cells": int(grid.size - open_count),
                "start_point": [int(start_point[0]), int(start_point[1])],
                "end_point": [int(end_point[0]), int(end_point[1])],
            },
        }

    @staticmethod
    def _difficulty(score):
        for threshold, label in DIFFICULTY_LEVELS:
            if score < threshold:
                return label
        return DIFFICULTY_LEVELS[-1][1]

    @staticmethod
    def _normalize_algorithms(algorithms):
        if algorithms is None:
            candidates = list(SOLVER_ALGORITHMS)
        elif isinstance(algorithms, str):
            candidates = [algorithms]
        else:
            try:
                candidates = list(algorithms)
            except TypeError:
                return None, "algorithms must be a list of algorithm names"
        names = []
        for item in candidates:
            name = item.lower() if isinstance(item, str) else str(item)
            if name not in SOLVER_ALGORITHMS:
                return None, f"unsupported algorithm {item!r}; choose from {SOLVER_ALGORITHMS}"
            if name not in names:
                names.append(name)
        if not names:
            return None, "at least one algorithm must be specified"
        return names, None

    @staticmethod
    def _format_report(results):
        header = (
            f"{'Algorithm':<11}{'Found':<8}{'Avg Time (s)':<16}"
            f"{'Min Time (s)':<16}{'Max Time (s)':<16}{'Avg Explored':<16}{'Path Length':<12}"
        )
        lines = ["Algorithm Performance Comparison", "=" * len(header), header, "-" * len(header)]
        for name, data in results.items():
            lines.append(
                f"{name.upper():<11}{str(data['found_solution']):<8}"
                f"{data['average_time']:<16.6f}{data['min_time']:<16.6f}{data['max_time']:<16.6f}"
                f"{data['average_explored_nodes']:<16.1f}{data['path_length']:<12}"
            )
        return "\n".join(lines)

    @staticmethod
    def _recommend(results):
        found = {name: data for name, data in results.items() if data["found_solution"]}
        if not found:
            return ["No algorithm found a path; check that start_point and end_point are connected."]

        recommendations = []
        shortest = min(data["path_length"] for data in found.values())
        optimal = sorted(name for name, data in found.items() if data["path_length"] == shortest)
        recommendations.append(
            f"Shortest path length is {shortest}; "
            f"{', '.join(n.upper() for n in optimal)} returned an optimal path."
        )

        fastest = min(found, key=lambda n: found[n]["average_time"])
        recommendations.append(
            f"Fastest on this maze: {fastest.upper()} "
            f"(average {found[fastest]['average_time']:.6f} s)."
        )

        fewest = min(found, key=lambda n: found[n]["average_explored_nodes"])
        recommendations.append(
            f"Fewest explored nodes: {fewest.upper()} "
            f"(average {found[fewest]['average_explored_nodes']:.1f})."
        )

        if "dfs" in found and found["dfs"]["path_length"] > shortest:
            recommendations.append(
                "DFS returned a non-optimal path; avoid DFS when path quality matters."
            )

        if "astar" in found and "bfs" in found and found["bfs"]["average_explored_nodes"] > 0:
            ratio = found["astar"]["average_explored_nodes"] / found["bfs"]["average_explored_nodes"]
            recommendations.append(
                f"A* explored {ratio:.0%} of the nodes explored by BFS; "
                "prefer A* for large or complex mazes."
            )

        for preferred in ("astar", "bfs", "dfs"):
            if preferred in optimal:
                recommendations.append(f"Recommended algorithm: {preferred.upper()}.")
                break
        else:
            recommendations.append("Recommended algorithm: DFS (fastest single-path option).")
        return recommendations

    @staticmethod
    def _comparison_failure(message):
        return {
            "success": False,
            "error": message,
            "results": {},
            "report": "",
            "recommendations": [],
        }

    @staticmethod
    def _complexity_failure(message):
        return {
            "success": False,
            "error": message,
            "complexity_score": None,
            "difficulty": None,
            "statistics": {},
        }
