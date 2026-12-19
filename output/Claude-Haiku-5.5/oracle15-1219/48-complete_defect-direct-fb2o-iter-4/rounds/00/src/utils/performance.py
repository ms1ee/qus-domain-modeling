"""Performance comparison and maze complexity evaluation."""

import numpy as np

from algorithms.common import coerce_maze, is_int_value
from maze_validator import MazeValidator
from path_finder import PathFinder

SUPPORTED_ALGORITHMS = ("dfs", "bfs", "astar")


class PerformanceAnalyzer:
    """Compares path-finding algorithms and evaluates maze complexity."""

    def __init__(self, path_finder=None, validator=None):
        self.path_finder = path_finder or PathFinder()
        self.validator = validator or MazeValidator()

    @staticmethod
    def _failure(message):
        return {
            "success": False,
            "error": message,
            "results": {},
            "time_comparison": {},
            "explored_comparison": {},
            "path_length_comparison": {},
            "recommendations": [],
            "report": f"Comparison failed: {message}",
        }

    def compare_algorithms(self, maze_matrix, start_point, end_point,
                           algorithms=None, iterations=3):
        """Run the selected algorithms repeatedly and compare them.

        Args:
            maze_matrix: 2-D 0/1 maze matrix.
            start_point / end_point: [row, col] coordinates.
            algorithms: list of "dfs", "bfs", "astar" (default: all).
            iterations: positive number of timed repetitions per algorithm.

        Returns:
            dict with success, error, results (per-algorithm statistics),
            time_comparison, explored_comparison, path_length_comparison,
            recommendations (list[str]) and a text report.
        """
        if start_point is None or end_point is None:
            return self._failure("start_point and end_point are required")
        if not is_int_value(iterations) or iterations < 1:
            return self._failure("iterations must be a positive integer")

        if algorithms is None:
            algorithms = list(SUPPORTED_ALGORITHMS)
        elif isinstance(algorithms, str):
            algorithms = [algorithms]
        names = []
        for alg in algorithms:
            key = str(alg).strip().lower()
            if key not in SUPPORTED_ALGORITHMS:
                return self._failure(
                    f"unsupported algorithm '{alg}'; choose from {', '.join(SUPPORTED_ALGORITHMS)}"
                )
            if key not in names:
                names.append(key)
        if not names:
            return self._failure("no algorithms specified")

        report = self.validator.validate(maze_matrix, start_point, end_point)
        if not report["valid"]:
            return self._failure("invalid maze: " + report["message"])
        arr, _ = coerce_maze(maze_matrix)

        results = {}
        for name in names:
            times = []
            last = None
            for _ in range(iterations):
                res = self.path_finder.solve(name, arr, start_point, end_point)
                if res["error"] is not None:
                    return self._failure(f"{name} failed: {res['error']}")
                times.append(res["search_time"])
                last = res
            results[name] = {
                "found_solution": last["found_solution"],
                "avg_search_time": float(np.mean(times)),
                "min_search_time": float(np.min(times)),
                "max_search_time": float(np.max(times)),
                "explored_nodes_count": last["explored_nodes_count"],
                "path_length": last["path_length"],
                "iterations": iterations,
            }

        time_cmp = {k: v["avg_search_time"] for k, v in results.items()}
        explored_cmp = {k: v["explored_nodes_count"] for k, v in results.items()}
        length_cmp = {k: v["path_length"] for k, v in results.items()}
        recommendations = self._recommend(results)
        text = self._format_report(results, recommendations, iterations)

        return {
            "success": True,
            "error": None,
            "iterations": iterations,
            "results": results,
            "time_comparison": time_cmp,
            "explored_comparison": explored_cmp,
            "path_length_comparison": length_cmp,
            "recommendations": recommendations,
            "report": text,
        }

    @staticmethod
    def _recommend(results):
        recs = []
        found = {k: v for k, v in results.items() if v["found_solution"]}
        if not found:
            return ["No algorithm found a path; check that start and end points are connected."]

        fastest = min(found, key=lambda k: found[k]["avg_search_time"])
        recs.append(
            f"Fastest average search time: {fastest} "
            f"({found[fastest]['avg_search_time']:.6f} s)."
        )
        shortest = min(v["path_length"] for v in found.values())
        optimal = [k for k, v in found.items() if v["path_length"] == shortest]
        recs.append(f"Shortest path length {shortest} achieved by: {', '.join(optimal)}.")
        for k, v in found.items():
            if v["path_length"] > shortest and shortest > 0:
                pct = (v["path_length"] - shortest) / shortest * 100
                recs.append(
                    f"{k} path is {pct:.1f}% longer than the optimal path; "
                    "avoid it when the shortest route matters."
                )
        if "astar" in found and "bfs" in found and found["bfs"]["explored_nodes_count"] > 0:
            ratio = found["astar"]["explored_nodes_count"] / found["bfs"]["explored_nodes_count"]
            recs.append(f"A* explored {ratio * 100:.1f}% of the nodes explored by BFS.")
            if ratio < 1:
                recs.append("Recommendation: use A* for large or complex mazes; "
                            "use BFS when simplicity matters more than speed.")
            else:
                recs.append("Recommendation: on this maze BFS is as efficient as A*; "
                            "either is suitable.")
        if "dfs" in found:
            recs.append("DFS uses the least memory and suits cases where any single path "
                        "is sufficient, but it does not guarantee the shortest path.")
        return recs

    @staticmethod
    def _format_report(results, recommendations, iterations):
        lines = [f"Algorithm performance comparison ({iterations} iteration(s))", "-" * 60]
        lines.append(f"{'algorithm':<10}{'avg time (s)':>16}{'explored':>12}{'path length':>14}  found")
        for name, v in results.items():
            lines.append(
                f"{name:<10}{v['avg_search_time']:>16.6f}{v['explored_nodes_count']:>12}"
                f"{v['path_length']:>14}  {v['found_solution']}"
            )
        lines.append("-" * 60)
        lines.append("Recommendations:")
        lines.extend(f"  - {r}" for r in recommendations)
        return "\n".join(lines)

    def evaluate_complexity(self, maze_matrix, start_point=None, end_point=None):
        """Evaluate the complexity of a maze.

        If start/end are omitted, the first and last open cells in row-major
        order are used.

        Returns:
            dict with success, error, complexity_score (0-100 or None when
            unsolvable), difficulty (str), and statistics (path_length,
            branch_points, dead_ends, corridor_cells, open_cells, wall_cells,
            solvable).
        """
        arr, errors = coerce_maze(maze_matrix)
        if errors:
            return {"success": False, "error": "invalid maze: " + "; ".join(errors),
                    "complexity_score": None, "difficulty": None, "statistics": {}}
        grid = arr == 0
        open_cells = np.argwhere(grid)
        if open_cells.size == 0:
            return {"success": False, "error": "maze contains no open cells",
                    "complexity_score": None, "difficulty": None, "statistics": {}}

        if start_point is None:
            start_point = [int(open_cells[0][0]), int(open_cells[0][1])]
        if end_point is None:
            end_point = [int(open_cells[-1][0]), int(open_cells[-1][1])]
        report = self.validator.validate(arr, start_point, end_point)
        if not report["valid"] and report["connected"] is None:
            return {"success": False, "error": "invalid input: " + report["message"],
                    "complexity_score": None, "difficulty": None, "statistics": {}}

        solution = self.path_finder.solve("bfs", arr, start_point, end_point)
        solvable = bool(solution["found_solution"])
        path_length = int(solution["path_length"]) if solvable else 0

        padded = np.pad(grid.astype(np.int16), 1)
        neighbor_count = (padded[:-2, 1:-1] + padded[2:, 1:-1]
                          + padded[1:-1, :-2] + padded[1:-1, 2:])
        branch_points = int(np.sum(grid & (neighbor_count >= 3)))
        dead_ends = int(np.sum(grid & (neighbor_count == 1)))
        corridor_cells = int(np.sum(grid & (neighbor_count == 2)))
        open_count = int(np.count_nonzero(grid))
        wall_count = int(arr.size - open_count)

        statistics = {
            "path_length": path_length,
            "branch_points": branch_points,
            "dead_ends": dead_ends,
            "corridor_cells": corridor_cells,
            "open_cells": open_count,
            "wall_cells": wall_count,
            "solvable": solvable,
        }
        if not solvable:
            return {"success": True, "error": None, "complexity_score": None,
                    "difficulty": "Unsolvable", "statistics": statistics}

        branch_density = branch_points / open_count
        dead_end_density = dead_ends / open_count
        path_ratio = path_length / open_count
        score = 100.0 * (
            0.4 * min(1.0, path_ratio / 0.3)
            + 0.3 * min(1.0, branch_density / 0.15)
            + 0.3 * min(1.0, dead_end_density / 0.1)
        )
        score = round(score, 2)
        if score < 25:
            difficulty = "Easy"
        elif score < 50:
            difficulty = "Medium"
        elif score < 75:
            difficulty = "Hard"
        else:
            difficulty = "Expert"
        return {"success": True, "error": None, "complexity_score": score,
                "difficulty": difficulty, "statistics": statistics}
