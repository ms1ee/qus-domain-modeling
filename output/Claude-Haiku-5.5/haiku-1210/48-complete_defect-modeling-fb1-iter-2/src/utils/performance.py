"""Algorithm performance comparison and maze complexity evaluation."""

import numpy as np

from algorithms.common import is_int, open_neighbors, parse_search_inputs, to_matrix
from path_finder import PathFinder

SUPPORTED_ALGORITHMS = ("dfs", "bfs", "astar")
DEFAULT_ITERATIONS = 3


class PerformanceAnalyzer:
    """Compare pathfinding algorithms and evaluate maze complexity.

    Attributes:
        iterations: default number of timing iterations per algorithm.
    """

    def __init__(self, iterations=DEFAULT_ITERATIONS):
        self.iterations = iterations
        self.pathfinder = PathFinder()

    def compare_algorithms(
        self, maze_matrix, start_point, end_point, algorithms=None, iterations=None
    ):
        """Run several algorithms repeatedly and build a comparison report.

        Returns:
            dict with keys: success, error, comparison (per-algorithm stats),
            comparison_data (alias of comparison), recommendations (list[str]),
            recommendation (str, joined recommendations), report (text).
            Per-algorithm entries contain found_solution, avg_search_time,
            search_time (alias), min/max_search_time, explored_nodes_count,
            nodes_explored (alias), path_length.
        """
        report = {
            "success": False,
            "error": None,
            "comparison": {},
            "comparison_data": {},
            "recommendations": [],
            "recommendation": "",
            "report": "",
        }
        iters = self.iterations if iterations is None else iterations
        if not is_int(iters) or iters < 1:
            report["error"] = "iterations must be a positive integer"
            return report
        algos = list(algorithms) if algorithms else list(SUPPORTED_ALGORITHMS)

        try:
            matrix, start, end = parse_search_inputs(maze_matrix, start_point, end_point)
        except ValueError as exc:
            report["error"] = str(exc)
            return report

        comparison = {}
        for alg in algos:
            name = str(alg).lower()
            if name not in SUPPORTED_ALGORITHMS:
                comparison[name] = {"success": False, "error": f"unsupported algorithm '{alg}'"}
                continue
            times = []
            last = None
            for _ in range(int(iters)):
                last = self.pathfinder.solve(name, matrix, list(start), list(end))
                if not last["success"]:
                    break
                times.append(last["search_time"])
            if last is None or not last["success"] or not times:
                error = last["error"] if last is not None and last["error"] else "no successful runs"
                comparison[name] = {"success": False, "error": error}
                continue
            avg = float(sum(times) / len(times))
            comparison[name] = {
                "success": True,
                "found_solution": last["found_solution"],
                "avg_search_time": avg,
                "search_time": avg,
                "min_search_time": float(min(times)),
                "max_search_time": float(max(times)),
                "explored_nodes_count": last["explored_nodes_count"],
                "nodes_explored": last["explored_nodes_count"],
                "path_length": last["path_length"],
            }

        recs = self._recommend(comparison)
        report["comparison"] = comparison
        report["comparison_data"] = comparison
        report["recommendations"] = recs
        report["recommendation"] = " ".join(recs)
        report["report"] = self._format_report(comparison, int(iters))
        report["success"] = True
        return report

    @staticmethod
    def _recommend(comparison):
        valid = {
            k: v for k, v in comparison.items() if v.get("success") and v.get("found_solution")
        }
        if not valid:
            return ["No algorithm found a path; check maze connectivity and endpoints."]

        recs = []
        fastest = min(valid, key=lambda k: valid[k]["avg_search_time"])
        recs.append(
            f"Fastest average search time: {fastest} "
            f"({valid[fastest]['avg_search_time']:.6f} s)."
        )
        fewest = min(valid, key=lambda k: valid[k]["explored_nodes_count"])
        recs.append(
            f"Fewest explored nodes: {fewest} ({valid[fewest]['explored_nodes_count']} nodes)."
        )
        best_len = min(v["path_length"] for v in valid.values())
        optimal = [k for k, v in valid.items() if v["path_length"] == best_len]
        recs.append(
            f"Shortest path length: {best_len} cells; optimal algorithms: {', '.join(optimal)}."
        )
        non_optimal = [k for k in valid if k not in optimal]
        if non_optimal:
            recs.append(
                f"Non-optimal paths from: {', '.join(non_optimal)}; "
                "use bfs or astar when the shortest path is required."
            )
        if "astar" in optimal:
            recs.append("Recommended for complex mazes: astar (optimal path, guided search).")
        if "bfs" in optimal and "astar" not in optimal:
            recs.append("Recommended for multi-path mazes: bfs (guaranteed shortest path).")
        if "dfs" in valid:
            recs.append("Recommended for single-path mazes with low memory use: dfs.")
        return recs

    @staticmethod
    def _format_report(comparison, iters):
        lines = [
            "Algorithm performance comparison",
            f"Iterations per algorithm: {iters}",
            "",
            f"{'algorithm':<10}{'found':<8}{'avg_time(s)':<14}{'explored':<12}{'path_len':<10}",
        ]
        for name, stats in comparison.items():
            if not stats.get("success"):
                lines.append(f"{name:<10}error: {stats.get('error')}")
                continue
            lines.append(
                f"{name:<10}{str(stats['found_solution']):<8}"
                f"{stats['avg_search_time']:<14.6f}"
                f"{stats['explored_nodes_count']:<12}"
                f"{stats['path_length']:<10}"
            )
        return "\n".join(lines)

    def evaluate_complexity(self, maze_matrix, start_point=None, end_point=None):
        """Evaluate maze complexity.

        The score (0-100) is computed as::

            path_term   = min(1, path_length / open_cells * 4)
            branch_term = min(1, branch_points / open_cells * 5)
            dead_term   = min(1, dead_ends / open_cells * 5)
            score       = 100 * (0.5 * path_term + 0.25 * branch_term + 0.25 * dead_term)

        Difficulty: < 30 Easy, < 50 Medium, < 70 Hard, otherwise Expert.
        If no path exists between start and end, path_term is 0 and the
        difficulty is "Unsolvable".

        Returns:
            dict with keys: success, error, complexity_score, path_length,
            branch_points, dead_ends, difficulty_level, start_point, end_point.
        """
        result = {
            "success": False,
            "error": None,
            "complexity_score": 0.0,
            "path_length": 0,
            "branch_points": 0,
            "dead_ends": 0,
            "difficulty_level": None,
            "start_point": None,
            "end_point": None,
        }
        try:
            matrix = to_matrix(maze_matrix)
        except ValueError as exc:
            result["error"] = str(exc)
            return result

        opens = np.argwhere(matrix == 0)
        if len(opens) == 0:
            result["error"] = "maze has no open cells"
            return result

        if start_point is None or end_point is None:
            start = (int(opens[0][0]), int(opens[0][1]))
            end = (int(opens[-1][0]), int(opens[-1][1]))
        else:
            try:
                _, start, end = parse_search_inputs(matrix, start_point, end_point)
            except ValueError as exc:
                result["error"] = str(exc)
                return result

        path_length = 0
        solved = self.pathfinder.solve("bfs", matrix, list(start), list(end))
        if solved["success"] and solved["found_solution"]:
            path_length = solved["path_length"]
        else:
            path_length = 0

        branch_points = 0
        dead_ends = 0
        for row, col in opens:
            degree = sum(1 for _ in open_neighbors(matrix, (int(row), int(col))))
            if degree >= 3:
                branch_points += 1
            elif degree == 1:
                dead_ends += 1

        open_count = len(opens)
        path_term = min(1.0, path_length / open_count * 4)
        branch_term = min(1.0, branch_points / open_count * 5)
        dead_term = min(1.0, dead_ends / open_count * 5)
        score = round(100.0 * (0.5 * path_term + 0.25 * branch_term + 0.25 * dead_term), 2)

        if path_length == 0:
            difficulty = "Unsolvable"
        elif score < 30:
            difficulty = "Easy"
        elif score < 50:
            difficulty = "Medium"
        elif score < 70:
            difficulty = "Hard"
        else:
            difficulty = "Expert"

        result.update(
            success=True,
            complexity_score=float(score),
            path_length=int(path_length),
            branch_points=int(branch_points),
            dead_ends=int(dead_ends),
            difficulty_level=difficulty,
            start_point=[start[0], start[1]],
            end_point=[end[0], end[1]],
        )
        return result
