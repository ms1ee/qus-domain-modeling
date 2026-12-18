"""Performance analysis: algorithm comparison and maze complexity evaluation."""

import numpy as np

from algorithms.base import NEIGHBOR_OFFSETS, OPEN, bfs_distances
from maze_validator import MazeValidator
from path_finder import PathFinder


class PerformanceAnalyzer:
    """Compares pathfinding algorithms and scores maze complexity."""

    SUPPORTED_ALGORITHMS = ("dfs", "bfs", "astar")

    def __init__(self):
        self.iterations = 1
        self.path_finder = PathFinder()
        self.validator = MazeValidator(check_connectivity=False)

    def compare_algorithms(self, maze_matrix, start_point, end_point, algorithms=None, iterations=3) -> dict:
        """Run each algorithm ``iterations`` times and build a comparison report.

        Keys: success, error, iterations, algorithms, time_statistics,
        nodes_explored_comparison, path_length_comparison, found_solution, recommendations.
        """
        if algorithms is None:
            algorithms = list(self.SUPPORTED_ALGORITHMS)
        report = {
            "success": False,
            "error": None,
            "iterations": iterations,
            "algorithms": [],
            "time_statistics": {},
            "nodes_explored_comparison": {},
            "path_length_comparison": {},
            "found_solution": {},
            "recommendations": [],
        }
        if isinstance(iterations, bool) or not isinstance(iterations, (int, np.integer)) or iterations < 1:
            report["error"] = "iterations must be a positive integer"
            return report
        if not isinstance(algorithms, (list, tuple)) or not algorithms:
            report["error"] = "algorithms must be a non-empty list"
            return report

        names = []
        for algorithm in algorithms:
            key = algorithm.lower() if isinstance(algorithm, str) else None
            if key not in self.SUPPORTED_ALGORITHMS:
                report["error"] = f"unsupported algorithm {algorithm!r}; choose from {list(self.SUPPORTED_ALGORITHMS)}"
                return report
            if key not in names:
                names.append(key)

        validation = self.validator.validate(maze_matrix, start_point, end_point)
        if not validation["valid"]:
            report["error"] = "; ".join(validation["error_messages"])
            return report

        runs = int(iterations)
        for name in names:
            times = []
            last = None
            for _ in range(runs):
                last = self.path_finder.solve(name, maze_matrix, start_point, end_point)
                times.append(float(last["search_time"]))
            t = np.asarray(times, dtype=float)
            report["time_statistics"][name] = {
                "mean": float(t.mean()),
                "min": float(t.min()),
                "max": float(t.max()),
                "runs": runs,
            }
            report["nodes_explored_comparison"][name] = int(last["explored_nodes_count"])
            report["path_length_comparison"][name] = int(last["path_length"])
            report["found_solution"][name] = bool(last["found_solution"])

        report["algorithms"] = names
        report["recommendations"] = self._recommend(report)
        report["success"] = True
        return report

    @staticmethod
    def _recommend(report) -> list:
        names = report["algorithms"]
        found = [n for n in names if report["found_solution"][n]]
        if not found:
            return ["No algorithm found a path between the start and end points; the maze may be disconnected."]

        lengths = report["path_length_comparison"]
        times = report["time_statistics"]
        nodes = report["nodes_explored_comparison"]
        min_len = min(lengths[n] for n in found)
        optimal = [n for n in found if lengths[n] == min_len]

        fastest = min(optimal, key=lambda n: times[n]["mean"])
        recs = [f"Recommended algorithm: {fastest} (optimal path length {min_len}, "
                f"mean search time {times[fastest]['mean']:.6f}s)"]
        fewest = min(optimal, key=lambda n: nodes[n])
        if fewest != fastest:
            recs.append(f"{fewest} explores the fewest nodes among optimal algorithms ({nodes[fewest]} nodes)")
        for n in found:
            if n not in optimal:
                recs.append(f"{n} returns a path of length {lengths[n]} (optimal is {min_len}); "
                            f"avoid it when the shortest path is required")
        return recs

    def evaluate_complexity(self, maze_matrix) -> dict:
        """Score maze complexity from path length, branch points and dead ends.

        Score = 0.5 * path_length + 0.3 * branch_points + 0.2 * dead_ends,
        so larger mazes with more structure score higher.
        Difficulty: <15 Easy, <35 Medium, <70 Hard, otherwise Very Hard.
        """
        assessment = {
            "success": False,
            "error": None,
            "complexity_score": 0.0,
            "path_length": 0,
            "branch_points": 0,
            "dead_ends": 0,
            "difficulty_level": None,
            "open_cells": 0,
            "shape": None,
        }
        validation = self.validator.validate(maze_matrix)
        if not validation["valid"]:
            assessment["error"] = "; ".join(validation["error_messages"])
            return assessment

        maze = np.asarray(maze_matrix).astype(np.uint8)
        rows, cols = maze.shape
        open_cells = np.argwhere(maze == OPEN)
        branch = dead = 0
        for r, c in open_cells:
            r, c = int(r), int(c)
            degree = 0
            for dr, dc in NEIGHBOR_OFFSETS:
                nr, nc = r + dr, c + dc
                if 0 <= nr < rows and 0 <= nc < cols and maze[nr, nc] == OPEN:
                    degree += 1
            if degree >= 3:
                branch += 1
            elif degree == 1:
                dead += 1

        start = self._nearest_open(open_cells, (1, 1))
        end = self._nearest_open(open_cells, (rows - 2, cols - 2))
        distances = bfs_distances(maze, start)
        path_length = distances[end] + 1 if end in distances else 0

        score = round(0.5 * path_length + 0.3 * branch + 0.2 * dead, 2)
        if score < 15:
            difficulty = "Easy"
        elif score < 35:
            difficulty = "Medium"
        elif score < 70:
            difficulty = "Hard"
        else:
            difficulty = "Very Hard"

        assessment.update({
            "success": True,
            "complexity_score": float(score),
            "path_length": int(path_length),
            "branch_points": int(branch),
            "dead_ends": int(dead),
            "difficulty_level": difficulty,
            "open_cells": int(len(open_cells)),
            "shape": (rows, cols),
        })
        return assessment

    @staticmethod
    def _nearest_open(open_cells, target):
        diffs = np.abs(open_cells[:, 0] - target[0]) + np.abs(open_cells[:, 1] - target[1])
        idx = int(np.argmin(diffs))
        return int(open_cells[idx, 0]), int(open_cells[idx, 1])
