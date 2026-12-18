"""Algorithm comparison and maze complexity assessment."""

import statistics

import numpy as np

from config import OPEN, SUPPORTED_SOLVERS
from grid_utils import check_matrix, neighbors, validate_search_inputs
from path_finder import PathFinder


class PerformanceAnalyzer:
    """Benchmarks pathfinding algorithms and scores maze complexity."""

    DIFFICULTY_LEVELS = ((50.0, "Easy"), (150.0, "Medium"), (400.0, "Hard"))

    def __init__(self, iterations=3):
        self.iterations = iterations
        self.last_report = None

    def compare_algorithms(self, maze_matrix, start_point, end_point, algorithms, iterations) -> dict:
        """Compare pathfinding algorithms on one maze.

        Returns:
            dict with keys: success, error, algorithms, iterations,
            time_statistics (mean/min/max/stdev per algorithm),
            node_count_comparison, path_length_comparison, found_solution,
            recommended_algorithm (str or None), recommendations (list[str]).
        """
        report = {
            "success": False, "error": None, "algorithms": [], "iterations": 0,
            "time_statistics": {}, "node_count_comparison": {},
            "path_length_comparison": {}, "found_solution": {},
            "recommended_algorithm": None, "recommendations": [],
        }
        if algorithms is None:
            algorithms = list(SUPPORTED_SOLVERS)
        if not isinstance(algorithms, (list, tuple)) or not algorithms:
            report["error"] = "algorithms must be a non-empty list"
            return report
        names = []
        for alg in algorithms:
            if not isinstance(alg, str) or alg.strip().lower() not in SUPPORTED_SOLVERS:
                report["error"] = f"unsupported algorithm {alg!r}; choose from {list(SUPPORTED_SOLVERS)}"
                return report
            key = alg.strip().lower()
            if key not in names:
                names.append(key)

        runs = self.iterations if iterations is None else iterations
        if isinstance(runs, bool) or not isinstance(runs, (int, np.integer)) or runs < 1:
            report["error"] = "iterations must be a positive integer"
            return report

        _, _, error = validate_search_inputs(maze_matrix, start_point, end_point)
        if error is not None:
            report["error"] = error
            return report

        finder = PathFinder()
        for name in names:
            times = []
            first = None
            for _ in range(int(runs)):
                res = finder.solve(name, maze_matrix, start_point, end_point)
                times.append(res["search_time"])
                if first is None:
                    first = res
            report["time_statistics"][name] = {
                "mean": float(statistics.mean(times)),
                "min": float(min(times)),
                "max": float(max(times)),
                "stdev": float(statistics.pstdev(times)) if len(times) > 1 else 0.0,
            }
            report["node_count_comparison"][name] = first["explored_nodes_count"]
            report["path_length_comparison"][name] = first["path_length"]
            report["found_solution"][name] = first["found_solution"]

        best, recommendations = self._recommend(report, names)
        report["algorithms"] = names
        report["iterations"] = int(runs)
        report["recommended_algorithm"] = best
        report["recommendations"] = recommendations
        report["success"] = True
        self.last_report = report
        return report

    @staticmethod
    def _recommend(report, names):
        found = [a for a in names if report["found_solution"][a]]
        if not found:
            return None, ["No algorithm found a path between start_point and end_point; "
                          "check the maze connectivity."]
        lengths = report["path_length_comparison"]
        times = report["time_statistics"]
        nodes = report["node_count_comparison"]
        min_len = min(lengths[a] for a in found)
        optimal = [a for a in found if lengths[a] == min_len]
        best = min(optimal, key=lambda a: (times[a]["mean"], nodes[a]))
        recs = [
            f"Recommended algorithm: {best} (optimal path length {min_len} steps, "
            f"fastest among optimal solvers)."
        ]
        for a in found:
            if a not in optimal:
                recs.append(
                    f"{a} returned a path of {lengths[a]} steps, {lengths[a] - min_len} steps "
                    f"longer than optimal; avoid it when the shortest path matters."
                )
        if "astar" in found and "bfs" in found and nodes["bfs"] > 0:
            ratio = 100.0 * nodes["astar"] / nodes["bfs"]
            recs.append(f"A* explored {ratio:.1f}% of the nodes explored by BFS.")
        fastest = min(found, key=lambda a: times[a]["mean"])
        recs.append(f"Fastest on average: {fastest}.")
        missing = [a for a in names if not report["found_solution"][a]]
        if missing:
            recs.append(f"No path found by: {', '.join(missing)}.")
        return best, recs

    def assess_complexity(self, maze_matrix) -> dict:
        """Compute structural statistics and a complexity score for a maze.

        The score grows with path length, branch points, dead ends and the
        number of open cells, so larger and more intricate mazes score higher.

        Returns:
            dict with keys: success, error, complexity_score, path_length,
            branch_points, dead_ends, open_cells, difficulty_level, size.
        """
        result = {
            "success": False, "error": None, "complexity_score": 0.0,
            "path_length": 0, "branch_points": 0, "dead_ends": 0,
            "open_cells": 0, "difficulty_level": None, "size": None,
        }
        err = check_matrix(maze_matrix)
        if err is not None:
            result["error"] = err
            return result
        open_positions = np.argwhere(maze_matrix == OPEN)
        if len(open_positions) == 0:
            result["error"] = "maze has no open cells"
            return result

        branch = 0
        dead = 0
        for r, c in open_positions:
            degree = sum(1 for _ in neighbors(maze_matrix, int(r), int(c)))
            if degree == 1:
                dead += 1
            elif degree >= 3:
                branch += 1

        start = [int(open_positions[0][0]), int(open_positions[0][1])]
        end = [int(open_positions[-1][0]), int(open_positions[-1][1])]
        path = PathFinder().solve("bfs", maze_matrix, start, end)
        path_length = path["path_length"] if path["found_solution"] else 0

        n_open = int(len(open_positions))
        score = round(0.5 * path_length + 0.25 * branch + 0.25 * dead + 0.05 * n_open, 2)
        difficulty = "Expert"
        for limit, label in self.DIFFICULTY_LEVELS:
            if score < limit:
                difficulty = label
                break

        result.update({
            "success": True,
            "complexity_score": float(score),
            "path_length": int(path_length),
            "branch_points": int(branch),
            "dead_ends": int(dead),
            "open_cells": n_open,
            "difficulty_level": difficulty,
            "size": [int(maze_matrix.shape[0]), int(maze_matrix.shape[1])],
        })
        return result
