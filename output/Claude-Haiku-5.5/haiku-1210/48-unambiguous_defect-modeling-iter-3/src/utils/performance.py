"""Performance comparison of pathfinding algorithms and maze complexity evaluation."""

import numpy as np

from algorithms.bfs_solver import BFSSolver
from algorithms.common import OPEN, iter_neighbors, prepare_search, validate_matrix
from path_finder import PathFinder


class PerformanceAnalyzer:
    """Compare pathfinding algorithms on a maze.

    Attributes:
        iterations: default number of iterations per algorithm.
        path_finder: PathFinder used for running the searches.
    """

    DEFAULT_ALGORITHMS = ("dfs", "bfs", "astar")

    def __init__(self, path_finder=None):
        self.path_finder = path_finder if path_finder is not None else PathFinder()
        self.iterations = 1

    def compare_algorithms(self, maze_matrix, start_point, end_point,
                           algorithms=None, iterations=3):
        """Run each algorithm repeatedly and build a comparison report.

        Returns:
            dict with success, error, algorithms, iterations, time_statistics,
            node_count_comparison, path_length_comparison,
            recommended_algorithm, recommendations (list[str]).
        """
        report = {
            "success": False,
            "error": None,
            "algorithms": [],
            "iterations": 0,
            "time_statistics": {},
            "node_count_comparison": {},
            "path_length_comparison": {},
            "recommended_algorithm": None,
            "recommendations": [],
        }
        try:
            if algorithms is None:
                algorithms = list(self.DEFAULT_ALGORITHMS)
            if isinstance(algorithms, str) or not isinstance(algorithms, (list, tuple)):
                raise TypeError("algorithms must be a list of algorithm names")
            if not algorithms:
                raise ValueError("algorithms must not be empty")
            names = []
            for alg in algorithms:
                if not isinstance(alg, str) or alg.strip().lower() not in PathFinder.SUPPORTED_ALGORITHMS:
                    raise ValueError(f"unsupported algorithm {alg!r}; choose from "
                                     f"{PathFinder.SUPPORTED_ALGORITHMS}")
                name = alg.strip().lower()
                if name not in names:
                    names.append(name)
            if isinstance(iterations, bool) or not isinstance(iterations, (int, np.integer)) \
                    or iterations < 1:
                raise ValueError("iterations must be a positive integer")
            iterations = int(iterations)

            arr, start, end, err = prepare_search(maze_matrix, start_point, end_point)
            if err:
                raise ValueError(err)

            runs = {name: [] for name in names}
            for _ in range(iterations):
                for name in names:
                    result = self.path_finder.solve(name, arr, list(start), list(end))
                    if result.get("error"):
                        raise ValueError(f"{name} failed: {result['error']}")
                    runs[name].append(result)

            found_map, plen_map, time_map, node_map = {}, {}, {}, {}
            for name in names:
                results = runs[name]
                times = [r["search_time"] for r in results]
                time_map[name] = {
                    "mean": float(np.mean(times)),
                    "min": float(np.min(times)),
                    "max": float(np.max(times)),
                }
                node_map[name] = float(np.mean([r["explored_nodes_count"] for r in results]))
                plen_map[name] = int(results[-1]["path_length"])
                found_map[name] = all(r["found_solution"] for r in results)

            report["time_statistics"] = time_map
            report["node_count_comparison"] = node_map
            report["path_length_comparison"] = plen_map
            report["algorithms"] = names
            report["iterations"] = iterations
            report["recommendations"], report["recommended_algorithm"] = self._recommend(
                names, found_map, plen_map, time_map, node_map)
            report["success"] = True
        except (TypeError, ValueError) as exc:
            report["error"] = str(exc)
        except Exception as exc:  # defensive
            report["error"] = f"unexpected error during comparison: {exc}"
        return report

    @staticmethod
    def _recommend(names, found_map, plen_map, time_map, node_map):
        recs = []
        found = [n for n in names if found_map[n]]
        if not found:
            recs.append("No algorithm found a path; verify that start and end are "
                        "connected through open cells.")
            return recs, None

        optimal = min(plen_map[n] for n in found)
        optimal_algs = [n for n in found if plen_map[n] == optimal]
        recommended = min(optimal_algs, key=lambda n: time_map[n]["mean"])
        recs.append(f"Recommended algorithm: {recommended} (shortest path length {optimal}, "
                    f"mean time {time_map[recommended]['mean']:.6f} s)")
        for name in found:
            if name not in optimal_algs:
                recs.append(f"{name} returned a path of length {plen_map[name]} instead of "
                            f"the optimal {optimal}; avoid it when the shortest path is required.")
        for name in names:
            if not found_map[name]:
                recs.append(f"{name} did not find a path.")
        if "astar" in node_map and "bfs" in node_map and node_map["bfs"] > 0:
            ratio = node_map["astar"] / node_map["bfs"] * 100.0
            recs.append(f"A* explored {ratio:.1f}% of the nodes explored by BFS.")
        if "dfs" in found_map and found_map["dfs"] and plen_map["dfs"] > optimal:
            recs.append("DFS has the lowest memory footprint for single-path searches but "
                        "does not guarantee short paths.")
        return recs, recommended


class ComplexityEvaluator:
    """Evaluate structural complexity of a maze.

    The start is the first open cell and the end is the last open cell in
    row-major order. Score = path_length + 0.5 * (branch_points + dead_ends)
    + 0.1 * open_cells. Difficulty: <40 easy, <100 medium, <200 hard, else expert.
    """

    THRESHOLDS = ((40.0, "easy"), (100.0, "medium"), (200.0, "hard"))

    def evaluate(self, maze_matrix):
        """Return a complexity report dictionary."""
        report = {
            "success": False,
            "error": None,
            "complexity_score": 0.0,
            "path_length": 0,
            "branch_points": 0,
            "dead_ends": 0,
            "open_cells": 0,
            "difficulty_level": None,
        }
        try:
            arr, errors = validate_matrix(maze_matrix)
            if errors:
                report["error"] = "; ".join(errors)
                return report
            open_cells = np.argwhere(arr == OPEN)
            if len(open_cells) == 0:
                report["error"] = "maze contains no open cells"
                return report

            start = [int(open_cells[0][0]), int(open_cells[0][1])]
            end = [int(open_cells[-1][0]), int(open_cells[-1][1])]
            search = BFSSolver().solve(arr, start, end)
            path_length = int(search["path_length"]) if search["found_solution"] else 0

            branch = dead = 0
            for r, c in open_cells:
                node = (int(r), int(c))
                degree = sum(1 for nb in iter_neighbors(node, arr.shape) if arr[nb] == OPEN)
                if degree >= 3:
                    branch += 1
                elif degree == 1:
                    dead += 1

            n_open = int(len(open_cells))
            score = round(float(path_length + 0.5 * (branch + dead) + 0.1 * n_open), 2)
            difficulty = "expert"
            for limit, label in self.THRESHOLDS:
                if score < limit:
                    difficulty = label
                    break

            report.update({
                "success": True,
                "complexity_score": score,
                "path_length": path_length,
                "branch_points": branch,
                "dead_ends": dead,
                "open_cells": n_open,
                "difficulty_level": difficulty,
            })
        except Exception as exc:  # defensive
            report["error"] = f"unexpected error during evaluation: {exc}"
        return report
