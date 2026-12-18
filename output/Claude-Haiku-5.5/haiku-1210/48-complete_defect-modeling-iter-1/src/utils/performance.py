"""Performance comparison of pathfinding algorithms and maze complexity evaluation."""

import statistics

import numpy as np

from maze_validator import (
    OPEN_VALUE,
    MazeValidator,
    normalize_matrix,
    open_neighbors,
    parse_coordinate,
)
from path_finder import PathFinder

SUPPORTED_ALGORITHMS = ("dfs", "bfs", "astar")


def _summary(values):
    """Mean, min, max and population standard deviation of a list of numbers."""
    if not values:
        return {"mean": 0.0, "min": 0.0, "max": 0.0, "std": 0.0}
    values = [float(v) for v in values]
    return {
        "mean": statistics.fmean(values),
        "min": min(values),
        "max": max(values),
        "std": statistics.pstdev(values),
    }


class PerformanceAnalyzer:
    """Benchmarks several pathfinding algorithms on the same maze."""

    def __init__(self):
        self.finder = PathFinder()
        self.validator = MazeValidator()

    def compare_algorithms(self, maze_matrix, start_point, end_point, algorithms=None, iterations=3):
        """Run each algorithm several times and build a comparison report.

        Args:
            maze_matrix: maze matrix (0 open, 1 wall).
            start_point: [row, column] start.
            end_point: [row, column] end.
            algorithms: list of "dfs", "bfs", "astar" (defaults to all three).
            iterations: number of timed runs per algorithm (>= 1).

        Returns:
            dict with keys: success, error, algorithms, iterations, time_statistics,
            nodes_explored_comparison, path_length_comparison, recommendations (list[str]).
        """
        report = {
            "success": False,
            "error": None,
            "algorithms": [],
            "iterations": 0,
            "time_statistics": {},
            "nodes_explored_comparison": {},
            "path_length_comparison": {},
            "recommendations": [],
        }

        if algorithms is None:
            algorithms = list(SUPPORTED_ALGORITHMS)
        if isinstance(algorithms, str) or not isinstance(algorithms, (list, tuple)) or not algorithms:
            report["error"] = "algorithms must be a non-empty list of names"
            return report

        names = []
        for algorithm in algorithms:
            name = algorithm.strip().lower() if isinstance(algorithm, str) else None
            if name not in SUPPORTED_ALGORITHMS:
                report["error"] = f"unsupported algorithm {algorithm!r}; choose from dfs, bfs, astar"
                return report
            if name not in names:
                names.append(name)

        if isinstance(iterations, bool) or not isinstance(iterations, (int, np.integer)) or iterations < 1:
            report["error"] = f"iterations must be a positive integer, got {iterations!r}"
            return report

        arr, errors = normalize_matrix(maze_matrix)
        if errors:
            report["error"] = "invalid maze matrix: " + "; ".join(errors)
            return report

        validation = self.validator.validate(arr, start_point, end_point, check_connectivity=False)
        if not validation["valid"]:
            report["error"] = validation["message"]
            return report

        start = parse_coordinate(start_point, "start_point")
        end = parse_coordinate(end_point, "end_point")

        raw = {name: {"time": [], "nodes": [], "length": [], "found": []} for name in names}
        for _ in range(int(iterations)):
            for name in names:
                result = self.finder.solve(name, arr, start, end)
                if not result["success"]:
                    report["error"] = result["error"]
                    return report
                raw[name]["time"].append(result["search_time"])
                raw[name]["nodes"].append(result["explored_nodes_count"])
                raw[name]["length"].append(result["path_length"])
                raw[name]["found"].append(result["found_solution"])

        for name in names:
            data = raw[name]
            report["time_statistics"][name] = _summary(data["time"])
            report["nodes_explored_comparison"][name] = _summary(data["nodes"])
            length_summary = _summary(data["length"])
            length_summary["found"] = bool(all(data["found"]))
            report["path_length_comparison"][name] = length_summary

        report["algorithms"] = names
        report["iterations"] = int(iterations)
        report["recommendations"] = self._build_recommendations(report, names)
        report["success"] = True
        return report

    def _build_recommendations(self, report, names):
        recommendations = []
        found = [n for n in names if report["path_length_comparison"][n]["found"]]
        if not found:
            recommendations.append(
                "No tested algorithm found a path; verify that the start and end points are connected."
            )
            return recommendations

        times = report["time_statistics"]
        nodes = report["nodes_explored_comparison"]
        lengths = report["path_length_comparison"]

        fastest = min(found, key=lambda n: times[n]["mean"])
        recommendations.append(
            f"Fastest on average: {fastest} ({times[fastest]['mean'] * 1000:.3f} ms per search)."
        )

        fewest = min(found, key=lambda n: nodes[n]["mean"])
        recommendations.append(
            f"Fewest nodes explored: {fewest} ({nodes[fewest]['mean']:.0f} nodes on average)."
        )

        shortest = min(lengths[n]["mean"] for n in found)
        optimal = [n for n in found if abs(lengths[n]["mean"] - shortest) < 1e-9]
        recommendations.append(
            f"Shortest path length: {shortest:.0f} cells; algorithm(s) reaching it: {', '.join(optimal)}."
        )

        for name in found:
            if name not in optimal:
                extra = lengths[name]["mean"] - shortest
                recommendations.append(
                    f"{name} path is {extra:.0f} cells longer than optimal; "
                    "prefer bfs or astar when path optimality matters."
                )

        if "astar" in optimal and "bfs" in found and nodes["astar"]["mean"] < nodes["bfs"]["mean"]:
            recommendations.append(
                "A* returns an optimal path while exploring fewer nodes than BFS; "
                "recommended for large or complex mazes."
            )

        if "astar" in optimal:
            overall = "astar"
        elif "bfs" in optimal:
            overall = "bfs"
        else:
            overall = fastest
        recommendations.append(f"Overall recommendation: {overall}.")
        return recommendations


class ComplexityEvaluator:
    """Scores the complexity of a maze from its solution length and topology."""

    DEFAULT_WEIGHTS = {"path": 0.4, "branch": 0.3, "dead_end": 0.3}
    DIFFICULTY_LEVELS = ((25.0, "Easy"), (50.0, "Medium"), (75.0, "Hard"), (float("inf"), "Expert"))

    def __init__(self, weights=None):
        merged = dict(self.DEFAULT_WEIGHTS)
        if weights:
            merged.update(weights)
        for key, value in merged.items():
            if isinstance(value, bool) or not isinstance(value, (int, float)) or value < 0:
                raise ValueError(f"weight {key!r} must be a non-negative number, got {value!r}")
        total = sum(merged.values())
        if total <= 0:
            raise ValueError("at least one weight must be positive")
        self.weights = {key: float(value) / total for key, value in merged.items()}

    def evaluate(self, maze_matrix, start_point=None, end_point=None):
        """Evaluate a maze.

        Returns:
            dict with keys: success, error, complexity_score (0-100), path_length,
            branch_points, dead_ends, open_cells, solvable, difficulty_level.
        """
        report = {
            "success": False,
            "error": None,
            "complexity_score": 0.0,
            "path_length": 0,
            "branch_points": 0,
            "dead_ends": 0,
            "open_cells": 0,
            "solvable": False,
            "difficulty_level": "Unknown",
        }

        arr, errors = normalize_matrix(maze_matrix)
        if errors:
            report["error"] = "invalid maze matrix: " + "; ".join(errors)
            return report

        open_cells = [tuple(int(v) for v in cell) for cell in np.argwhere(arr == OPEN_VALUE)]
        if not open_cells:
            report["error"] = "maze contains no open cells"
            return report

        if start_point is None and end_point is None:
            start, end = open_cells[0], open_cells[-1]
        else:
            validation = MazeValidator().validate(arr, start_point, end_point, check_connectivity=False)
            if not validation["valid"]:
                report["error"] = validation["message"]
                return report
            start = parse_coordinate(start_point, "start_point")
            end = parse_coordinate(end_point, "end_point")

        branch_points = 0
        dead_ends = 0
        for cell in open_cells:
            degree = len(open_neighbors(arr, cell))
            if degree >= 3:
                branch_points += 1
            elif degree == 1:
                dead_ends += 1

        solution = PathFinder().solve("bfs", arr, start, end)
        if not solution["success"]:
            report["error"] = solution["error"]
            return report

        solvable = bool(solution["found_solution"])
        path_length = int(solution["path_length"])
        open_count = len(open_cells)

        path_term = 1.0 if not solvable else min(1.0, path_length / (0.5 * open_count))
        branch_term = min(1.0, branch_points * 3.0 / open_count)
        dead_term = min(1.0, dead_ends * 5.0 / open_count)

        score = 100.0 * (
            self.weights["path"] * path_term
            + self.weights["branch"] * branch_term
            + self.weights["dead_end"] * dead_term
        )
        score = round(max(0.0, min(100.0, score)), 2)

        difficulty = "Expert"
        for threshold, label in self.DIFFICULTY_LEVELS:
            if score < threshold:
                difficulty = label
                break

        report.update(
            success=True,
            complexity_score=score,
            path_length=path_length,
            branch_points=branch_points,
            dead_ends=dead_ends,
            open_cells=open_count,
            solvable=solvable,
            difficulty_level=difficulty,
        )
        return report
