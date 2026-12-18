"""Performance analysis: algorithm comparison and maze complexity scoring."""

import numpy as np

from config import PATH
from maze_validator import check_points, coerce_maze_matrix
from path_finder import PathFinder

DEFAULT_ALGORITHMS = ["dfs", "bfs", "astar"]


class PerformanceAnalyzer:
    """Compares pathfinding algorithms and evaluates maze complexity."""

    def __init__(self):
        self._finder = PathFinder()

    def compare_algorithms(self, maze_matrix, start_point, end_point,
                           algorithms=None, iterations=3):
        """Run each algorithm several times and build a comparison report.

        Returns a dict with keys: success, error, results (per-algorithm
        statistics), report (formatted text), recommendations (list[str]),
        fastest_algorithm, most_efficient_algorithm, optimal_algorithms.
        """
        if algorithms is None:
            algorithms = list(DEFAULT_ALGORITHMS)
        if isinstance(algorithms, str) or not isinstance(algorithms, (list, tuple)) \
                or len(algorithms) == 0:
            return self._failure("algorithms must be a non-empty list of algorithm names")
        if isinstance(iterations, (bool, np.bool_)) or not isinstance(
                iterations, (int, np.integer)) or iterations < 1:
            return self._failure("iterations must be a positive integer")
        iterations = int(iterations)

        results = {}
        for alg in algorithms:
            times = []
            last = None
            for _ in range(iterations):
                run = self._finder.solve(alg, maze_matrix, start_point, end_point)
                if not run["success"]:
                    return self._failure(run["error"])
                times.append(run["search_time"])
                last = run
            times_arr = np.asarray(times, dtype=float)
            results[str(alg)] = {
                "algorithm": last["algorithm"],
                "found_solution": bool(last["found_solution"]),
                "avg_search_time": float(np.mean(times_arr)),
                "min_search_time": float(np.min(times_arr)),
                "max_search_time": float(np.max(times_arr)),
                "std_search_time": float(np.std(times_arr)),
                "explored_nodes_count": int(last["explored_nodes_count"]),
                "path_length": int(last["path_length"]) if last["found_solution"] else None,
                "iterations": iterations,
            }

        recommendations = self._build_recommendations(results)
        report = self._format_report(results, iterations)
        found = {k: v for k, v in results.items() if v["found_solution"]}
        fastest = min(found, key=lambda k: found[k]["avg_search_time"]) if found else None
        efficient = min(found, key=lambda k: found[k]["explored_nodes_count"]) if found else None
        optimal = []
        if found:
            min_len = min(v["path_length"] for v in found.values())
            optimal = [k for k, v in found.items() if v["path_length"] == min_len]
        return {
            "success": True,
            "error": None,
            "results": results,
            "report": report,
            "recommendations": recommendations,
            "fastest_algorithm": fastest,
            "most_efficient_algorithm": efficient,
            "optimal_algorithms": optimal,
        }

    def evaluate_complexity(self, maze_matrix, start_point=None, end_point=None):
        """Score the maze complexity.

        If start/end are omitted, the first and last open cells (row-major) are
        used. Returns a dict with keys: success, error, complexity_score (0-100),
        difficulty_level, path_length, branch_points, dead_ends, statistics,
        warnings.
        """
        arr, errors = coerce_maze_matrix(maze_matrix)
        if errors:
            return self._failure("; ".join(errors))
        open_mask = arr == PATH
        open_coords = np.argwhere(open_mask)
        if open_coords.size == 0:
            return self._failure("maze has no open cells")

        s_in = start_point if start_point is not None else open_coords[0].tolist()
        e_in = end_point if end_point is not None else open_coords[-1].tolist()
        start, end, errs = check_points(arr, s_in, e_in)
        if errs:
            return self._failure("; ".join(errs))

        padded = np.pad(open_mask.astype(np.int64), 1)
        degree = (padded[:-2, 1:-1] + padded[2:, 1:-1]
                  + padded[1:-1, :-2] + padded[1:-1, 2:])
        degree = np.where(open_mask, degree, 0)
        branch_points = int(np.count_nonzero(degree >= 3))
        dead_ends = int(np.count_nonzero(degree == 1))

        warnings = []
        run = self._finder.solve("bfs", arr, list(start), list(end))
        found = bool(run["found_solution"])
        path_length = int(run["path_length"]) if found else None
        if not found:
            warnings.append("start and end are not connected; path-length factor set to 0")

        open_count = int(open_coords.shape[0])
        total = int(arr.size)
        branch_c = min(1.0, (branch_points / open_count) / 0.25)
        dead_c = min(1.0, (dead_ends / open_count) / 0.15)
        path_c = min(1.0, (path_length / open_count) / 0.2) if found else 0.0
        score = round(100.0 * (0.35 * branch_c + 0.35 * dead_c + 0.30 * path_c), 2)

        if score < 25:
            difficulty = "easy"
        elif score < 50:
            difficulty = "medium"
        elif score < 75:
            difficulty = "hard"
        else:
            difficulty = "expert"

        return {
            "success": True,
            "error": None,
            "complexity_score": float(score),
            "difficulty_level": difficulty,
            "path_length": path_length,
            "branch_points": branch_points,
            "dead_ends": dead_ends,
            "statistics": {
                "path_length": path_length,
                "branch_points": branch_points,
                "dead_ends": dead_ends,
                "open_cells": open_count,
                "total_cells": total,
                "open_ratio": open_count / total,
            },
            "warnings": warnings,
        }

    @staticmethod
    def _build_recommendations(results):
        found = {k: v for k, v in results.items() if v["found_solution"]}
        if not found:
            return ["No algorithm found a path between start and end; "
                    "verify that the maze is connected."]
        recs = []
        fastest = min(found, key=lambda k: found[k]["avg_search_time"])
        recs.append(f"Fastest average search time: {fastest} "
                    f"({found[fastest]['avg_search_time'] * 1000:.3f} ms).")
        fewest = min(found, key=lambda k: found[k]["explored_nodes_count"])
        recs.append(f"Fewest nodes explored: {fewest} "
                    f"({found[fewest]['explored_nodes_count']} nodes).")

        min_len = min(v["path_length"] for v in found.values())
        optimal = [k for k, v in found.items() if v["path_length"] == min_len]
        recs.append(f"Shortest path length {min_len} achieved by: {', '.join(optimal)}.")
        for k, v in found.items():
            if v["path_length"] > min_len:
                recs.append(f"{k} path is {v['path_length'] - min_len} steps longer "
                            "than optimal; use bfs or astar when the shortest path is required.")

        if "bfs" in found and "astar" in found and found["bfs"]["explored_nodes_count"] > 0:
            ratio = found["astar"]["explored_nodes_count"] / found["bfs"]["explored_nodes_count"]
            if ratio <= 0.5:
                recs.append(f"A* explored {ratio * 100:.1f}% of the nodes explored by BFS; "
                            "recommended for large or complex mazes.")
            elif ratio < 0.8:
                recs.append(f"A* explored {ratio * 100:.1f}% of the BFS nodes; moderate "
                            "savings, still preferred for optimal paths in larger mazes.")
            else:
                recs.append(f"A* explored {ratio * 100:.1f}% of the BFS nodes; little saving "
                            "on this maze, BFS is equally optimal and simpler.")
        if "dfs" in found:
            recs.append("DFS uses the least memory and suits single-path mazes, "
                        "but it does not guarantee the shortest path.")

        best_pool = [k for k in optimal]
        best = min(best_pool, key=lambda k: found[k]["explored_nodes_count"])
        recs.append(f"Recommended algorithm: {best} (optimal path with the lowest "
                    "exploration cost among optimal solvers).")
        return recs

    @staticmethod
    def _format_report(results, iterations):
        lines = [
            "Algorithm performance comparison",
            f"Iterations per algorithm: {iterations}",
            "",
            f"{'Algorithm':<12}{'Found':<8}{'Avg time (ms)':<16}{'Std (ms)':<12}"
            f"{'Explored':<12}{'Path length':<12}",
        ]
        for name, r in results.items():
            length = "-" if r["path_length"] is None else str(r["path_length"])
            lines.append(
                f"{name:<12}{('yes' if r['found_solution'] else 'no'):<8}"
                f"{r['avg_search_time'] * 1000:<16.3f}{r['std_search_time'] * 1000:<12.3f}"
                f"{r['explored_nodes_count']:<12}{length:<12}")
        return "\n".join(lines)

    @staticmethod
    def _failure(message):
        return {"success": False, "error": message, "results": {},
                "report": "", "recommendations": [], "fastest_algorithm": None,
                "most_efficient_algorithm": None, "optimal_algorithms": []}
