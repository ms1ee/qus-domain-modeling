"""Algorithm performance comparison and maze complexity evaluation."""

import copy

import numpy as np

from algorithms.bfs_solver import BFSSolver
from algorithms.common import bfs_distances, normalize_point, validate_search_inputs
from maze_validator import MazeValidator
from path_finder import PathFinder


class PerformanceAnalyzer:
    """Benchmarks search algorithms on a maze and recommends one.

    Attributes:
        iterations: default number of timing iterations per algorithm.
    """

    SUPPORTED_ALGORITHMS = ("dfs", "bfs", "astar")

    def __init__(self, iterations=3, heuristic="manhattan"):
        self.iterations = iterations
        self.path_finder = PathFinder(heuristic=heuristic)

    def compare_algorithms(self, maze_matrix, start_point, end_point,
                           algorithms=None, iterations=None):
        """Compare the algorithms and return statistics and recommendations.

        Returns dict with success, error, statistics (list of dicts with
        algorithm_name, average_time, average_nodes_explored, path_length,
        found_solution), report (str), recommendations (list[str]) and
        best_algorithm.
        """
        output = {
            "success": False,
            "error": None,
            "statistics": [],
            "report": "",
            "recommendations": [],
            "best_algorithm": None,
        }
        if algorithms is None:
            algorithms = list(self.SUPPORTED_ALGORITHMS)
        if not isinstance(algorithms, (list, tuple)):
            output["error"] = "algorithms must be a list of algorithm names"
            return output
        names = []
        for algorithm in algorithms:
            if not isinstance(algorithm, str) or algorithm.strip().lower() not in self.SUPPORTED_ALGORITHMS:
                output["error"] = f"unsupported algorithm {algorithm!r}"
                return output
            names.append(algorithm.strip().lower())
        names = list(dict.fromkeys(names))
        if len(names) < 2:
            output["error"] = "at least two distinct algorithms are required for comparison"
            return output

        repeats = self.iterations if iterations is None else iterations
        if isinstance(repeats, bool) or not isinstance(repeats, (int, np.integer)) or repeats < 1:
            output["error"] = "iterations must be a positive integer"
            return output

        try:
            maze, start, end = validate_search_inputs(maze_matrix, start_point, end_point)
        except ValueError as exc:
            output["error"] = str(exc)
            return output

        stats = []
        for name in names:
            times, nodes = [], []
            found = True
            length = 0
            for _ in range(int(repeats)):
                result = self.path_finder.solve(name, maze, start, end)
                times.append(result["search_time"])
                nodes.append(result["explored_nodes_count"])
                found = found and result["found_solution"]
                length = result["path_length"]
            stats.append(
                {
                    "algorithm_name": name,
                    "average_time": float(np.mean(times)),
                    "average_nodes_explored": float(np.mean(nodes)),
                    "path_length": int(length),
                    "found_solution": bool(found),
                }
            )

        recommendations, best = self._recommend(stats)
        output.update(
            {
                "success": True,
                "statistics": stats,
                "report": self._format_report(stats, int(repeats)),
                "recommendations": recommendations,
                "best_algorithm": best,
            }
        )
        return output

    @staticmethod
    def _format_report(stats, repeats):
        lines = [
            f"Algorithm performance comparison ({repeats} iteration(s) each)",
            f"{'algorithm':<10}{'avg time (s)':>16}{'avg nodes':>14}{'path length':>14}{'found':>8}",
        ]
        for item in stats:
            lines.append(
                f"{item['algorithm_name']:<10}{item['average_time']:>16.6f}"
                f"{item['average_nodes_explored']:>14.1f}{item['path_length']:>14d}"
                f"{str(item['found_solution']):>8}"
            )
        return "\n".join(lines)

    @staticmethod
    def _recommend(stats):
        recommendations = []
        found = [item for item in stats if item["found_solution"]]
        if not found:
            recommendations.append(
                "No algorithm found a path; check maze connectivity and endpoints."
            )
            return recommendations, None

        fastest = min(found, key=lambda item: item["average_time"])
        recommendations.append(
            f"Fastest average search time: {fastest['algorithm_name']} "
            f"({fastest['average_time']:.6f} s)."
        )
        fewest = min(found, key=lambda item: item["average_nodes_explored"])
        recommendations.append(
            f"Fewest nodes explored: {fewest['algorithm_name']} "
            f"({fewest['average_nodes_explored']:.1f} nodes)."
        )
        shortest_length = min(item["path_length"] for item in found)
        optimal = [item for item in found if item["path_length"] == shortest_length]
        best = min(optimal, key=lambda item: item["average_time"])
        optimal_names = ", ".join(item["algorithm_name"] for item in optimal)
        recommendations.append(
            f"Shortest path length {shortest_length} found by: {optimal_names}."
        )
        recommendations.append(
            f"Recommended algorithm: {best['algorithm_name']} "
            f"(shortest path with the lowest average time among optimal solvers)."
        )
        longer = [item["algorithm_name"] for item in found if item["path_length"] > shortest_length]
        if longer:
            recommendations.append(
                f"Not recommended when path optimality matters: {', '.join(longer)} "
                f"returned longer paths."
            )
        return recommendations, best["algorithm_name"]


class ComplexityEvaluator:
    """Scores maze complexity from size, path length, branch points and dead ends.

    Attributes:
        scoring_rules: weights and difficulty thresholds used for scoring.
    """

    DEFAULT_RULES = {
        "path_length_weight": 0.5,
        "branch_point_weight": 0.3,
        "dead_end_weight": 0.2,
        "open_cell_weight": 0.05,
        "difficulty_thresholds": [[20.0, "easy"], [60.0, "medium"], [150.0, "hard"]],
        "expert_label": "expert",
    }

    def __init__(self, scoring_rules=None):
        self.scoring_rules = copy.deepcopy(self.DEFAULT_RULES)
        if scoring_rules is not None:
            if not isinstance(scoring_rules, dict):
                raise ValueError("scoring_rules must be a dict")
            self.scoring_rules.update(copy.deepcopy(scoring_rules))

    def evaluate(self, maze_matrix, start_point=None, end_point=None):
        """Evaluate the maze complexity.

        If endpoints are omitted, the first open cell is the start and the
        open cell farthest from it is the end.

        Returns dict with success, error, complexity_score, path_length,
        branch_points, dead_ends, open_cells, difficulty_level, start_point,
        end_point, rows, columns.
        """
        output = {
            "success": False,
            "error": None,
            "complexity_score": 0.0,
            "path_length": 0,
            "branch_points": 0,
            "dead_ends": 0,
            "open_cells": 0,
            "difficulty_level": None,
            "start_point": None,
            "end_point": None,
            "rows": 0,
            "columns": 0,
        }
        validation = MazeValidator(check_connectivity=False).validate(
            maze_matrix, start_point, end_point
        )
        if not validation["valid"]:
            output["error"] = validation["error"]
            return output

        maze = maze_matrix.astype(np.uint8)
        open_mask = maze == 0
        if not open_mask.any():
            output["error"] = "maze has no open cells"
            return output

        if start_point is None:
            first = np.argwhere(open_mask)[0]
            start = [int(first[0]), int(first[1])]
        else:
            start = normalize_point(start_point, "start_point")
        if end_point is None:
            distances = bfs_distances(maze, start)
            cell, _ = max(distances.items(), key=lambda item: item[1])
            end = [int(cell[0]), int(cell[1])]
        else:
            end = normalize_point(end_point, "end_point")

        path_length = BFSSolver().solve(maze, start, end)["path_length"]

        open_int = open_mask.astype(np.int32)
        padded = np.pad(open_int, 1, mode="constant", constant_values=0)
        neighbour_count = (
            padded[:-2, 1:-1] + padded[2:, 1:-1] + padded[1:-1, :-2] + padded[1:-1, 2:]
        )
        branch_points = int(np.count_nonzero(open_mask & (neighbour_count >= 3)))
        dead_ends = int(np.count_nonzero(open_mask & (neighbour_count == 1)))
        open_cells = int(open_mask.sum())

        rules = self.scoring_rules
        score = (
            path_length * rules["path_length_weight"]
            + branch_points * rules["branch_point_weight"]
            + dead_ends * rules["dead_end_weight"]
            + open_cells * rules["open_cell_weight"]
        )
        score = round(float(score), 2)
        difficulty = rules["expert_label"]
        for threshold, label in rules["difficulty_thresholds"]:
            if score < threshold:
                difficulty = label
                break

        output.update(
            {
                "success": True,
                "complexity_score": score,
                "path_length": int(path_length),
                "branch_points": branch_points,
                "dead_ends": dead_ends,
                "open_cells": open_cells,
                "difficulty_level": difficulty,
                "start_point": start,
                "end_point": end,
                "rows": int(maze.shape[0]),
                "columns": int(maze.shape[1]),
            }
        )
        return output
