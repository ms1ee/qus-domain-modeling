"""Performance analysis: algorithm comparison and maze complexity evaluation."""

import numpy as np

from algorithms.common import bfs_distances, find_farthest_cell, normalize_algorithm_name
from config import COMPLEXITY_THRESHOLDS, DIFFICULTY_EXPERT, SUPPORTED_SOLVERS
from maze_validator import MazeValidator
from path_finder import PathFinder

_LABELS = {"dfs": "DFS", "bfs": "BFS", "astar": "A*"}


class PerformanceAnalyzer:
    """Benchmark pathfinding algorithms and evaluate maze complexity."""

    def __init__(self):
        self._finder = PathFinder()
        self._validator = MazeValidator()

    def compare_algorithms(self, maze_matrix, start_point, end_point, algorithms, iterations):
        """Run each algorithm several times and build a comparison report.

        Args:
            maze_matrix: 2D maze (0 = path, 1 = wall).
            start_point, end_point: [row, col] coordinates.
            algorithms: list of "dfs", "bfs", "astar" (None means all).
            iterations: number of timed runs per algorithm (>= 1).

        Returns:
            dict with success, error, algorithms, results (per algorithm:
            found_solution, path_length, average/min/max time, explored counts),
            comparison (fastest, fewest explored, shortest path, rankings),
            recommended_algorithm and recommendations (list[str]).
        """
        report = {
            "success": False,
            "error": None,
            "algorithms": [],
            "results": {},
            "comparison": {},
            "recommended_algorithm": None,
            "recommendations": [],
        }
        try:
            names = self._normalize_algorithms(algorithms)
            runs = self._check_iterations(iterations)
            if start_point is None or end_point is None:
                raise ValueError("start_point and end_point are required")
            check = self._validator.check(maze_matrix, start_point, end_point, require_connected=False)
            if not check["valid"]:
                raise ValueError(check["message"])
            maze = np.asarray(maze_matrix)
            report["algorithms"] = names
            for name in names:
                report["results"][name] = self._benchmark(name, maze, start_point, end_point, runs)
            report["comparison"] = self._compare(report["results"])
            best, recs = self._recommend(report["results"])
            report["recommended_algorithm"] = best
            report["recommendations"] = recs
            report["success"] = True
        except (TypeError, ValueError) as exc:
            report["error"] = str(exc)
            report["recommendations"] = ["Analysis could not run; fix the reported error and retry."]
        except Exception as exc:
            report["error"] = f"unexpected error: {exc}"
            report["recommendations"] = ["Analysis could not run; fix the reported error and retry."]
        return report

    def evaluate_complexity(self, maze_matrix):
        """Compute structural statistics and a complexity score.

        The default start is the first open cell (row-major) and the end is the
        open cell farthest from it. Score = 0.5 * path_length + 0.25 * branch
        points + 0.25 * dead ends, so larger and more intricate mazes score higher.

        Returns:
            dict with success, error, complexity_score, difficulty and statistics
            (rows, cols, open_cells, wall_cells, path_length, branch_points,
            dead_ends, start_point, end_point).
        """
        report = {
            "success": False,
            "error": None,
            "complexity_score": 0.0,
            "difficulty": None,
            "statistics": {},
        }
        try:
            check = self._validator.check(maze_matrix, require_connected=False)
            if not check["valid"]:
                raise ValueError(check["message"])
            maze = np.asarray(maze_matrix)
            open_mask = maze == 0
            degrees = self._open_degrees(open_mask)

            open_cells = int(np.sum(open_mask))
            branch_points = int(np.sum(open_mask & (degrees >= 3)))
            dead_ends = int(np.sum(open_mask & (degrees == 1)))

            start = tuple(int(v) for v in np.argwhere(open_mask)[0])
            end = find_farthest_cell(open_mask, start)
            path_length = bfs_distances(open_mask, start)[end]

            raw = 0.5 * path_length + 0.25 * branch_points + 0.25 * dead_ends
            score = round(float(raw), 2)
            report["complexity_score"] = score
            report["difficulty"] = self._difficulty(score)
            report["statistics"] = {
                "rows": int(maze.shape[0]),
                "cols": int(maze.shape[1]),
                "open_cells": open_cells,
                "wall_cells": int(maze.size - open_cells),
                "path_length": int(path_length),
                "branch_points": branch_points,
                "dead_ends": dead_ends,
                "start_point": [start[0], start[1]],
                "end_point": [int(end[0]), int(end[1])],
            }
            report["success"] = True
        except (TypeError, ValueError) as exc:
            report["error"] = str(exc)
        except Exception as exc:
            report["error"] = f"unexpected error: {exc}"
        return report

    # ------------------------------------------------------------------ helpers

    @staticmethod
    def _normalize_algorithms(algorithms):
        if algorithms is None:
            return list(SUPPORTED_SOLVERS)
        if not isinstance(algorithms, (list, tuple)) or not algorithms:
            raise TypeError("algorithms must be a non-empty list of algorithm names")
        names = []
        for item in algorithms:
            name = normalize_algorithm_name(item)
            if name not in SUPPORTED_SOLVERS:
                raise ValueError(f"unsupported algorithm '{item}'; choose from dfs, bfs, astar")
            if name not in names:
                names.append(name)
        return names

    @staticmethod
    def _check_iterations(iterations):
        if isinstance(iterations, bool) or not isinstance(iterations, (int, np.integer)):
            raise TypeError("iterations must be an integer")
        if iterations < 1:
            raise ValueError(f"iterations must be at least 1, got {iterations}")
        return int(iterations)

    def _benchmark(self, name, maze, start, end, runs):
        times, explored = [], []
        last = None
        for _ in range(runs):
            result = self._finder.solve(name, maze, start, end)
            if not result["success"]:
                raise ValueError(result["error"])
            times.append(result["search_time"])
            explored.append(result["explored_nodes_count"])
            last = result
        return {
            "found_solution": last["found_solution"],
            "path_length": last["path_length"],
            "iterations": runs,
            "average_time": float(np.mean(times)),
            "min_time": float(np.min(times)),
            "max_time": float(np.max(times)),
            "explored_nodes_count": last["explored_nodes_count"],
            "average_explored_nodes": float(np.mean(explored)),
        }

    @staticmethod
    def _compare(results):
        found = {n: r for n, r in results.items() if r["found_solution"]}
        comparison = {
            "fastest_algorithm": min(results, key=lambda n: results[n]["average_time"]),
            "fewest_explored_algorithm": min(results, key=lambda n: results[n]["average_explored_nodes"]),
            "shortest_path_algorithm": min(found, key=lambda n: found[n]["path_length"]) if found else None,
            "time_ranking": sorted(results, key=lambda n: results[n]["average_time"]),
            "explored_ranking": sorted(results, key=lambda n: results[n]["average_explored_nodes"]),
            "path_length_ranking": sorted(found, key=lambda n: found[n]["path_length"]),
        }
        return comparison

    @staticmethod
    def _recommend(results):
        recs = []
        found = {n: r for n, r in results.items() if r["found_solution"]}
        if not found:
            return None, ["No algorithm found a path between the start and end points; verify reachability."]

        shortest = min(r["path_length"] for r in found.values())
        optimal = [n for n in found if found[n]["path_length"] == shortest]
        best = min(optimal, key=lambda n: found[n]["average_time"])
        recs.append(
            f"Recommended algorithm: {_LABELS[best]} (path length {shortest} steps, "
            f"average time {found[best]['average_time']:.6f} s)."
        )

        if "dfs" in found and found["dfs"]["path_length"] > shortest:
            extra = found["dfs"]["path_length"] - shortest
            recs.append(
                f"DFS path is {extra} steps longer than the optimal path; use DFS only when "
                f"any path suffices and memory is limited."
            )
        if "bfs" in results and "astar" in results and results["bfs"]["found_solution"] \
                and results["astar"]["found_solution"]:
            bfs_nodes = results["bfs"]["average_explored_nodes"]
            astar_nodes = results["astar"]["average_explored_nodes"]
            if bfs_nodes > 0:
                reduction = (1.0 - astar_nodes / bfs_nodes) * 100.0
                if reduction >= 0:
                    recs.append(f"A* explored {reduction:.1f}% fewer nodes than BFS on this maze.")
                else:
                    recs.append(f"A* explored {-reduction:.1f}% more nodes than BFS on this maze.")

        fastest = min(results, key=lambda n: results[n]["average_time"])
        if fastest not in optimal and results[fastest]["found_solution"]:
            recs.append(
                f"{_LABELS[fastest]} is the fastest but does not return the optimal path; "
                f"prefer {_LABELS[best]} when path quality matters."
            )
        return best, recs

    @staticmethod
    def _open_degrees(open_mask):
        padded = np.pad(open_mask.astype(np.int16), 1)
        return (
            padded[:-2, 1:-1]
            + padded[2:, 1:-1]
            + padded[1:-1, :-2]
            + padded[1:-1, 2:]
        )

    @staticmethod
    def _difficulty(score):
        for label, limit in COMPLEXITY_THRESHOLDS:
            if score < limit:
                return label
        return DIFFICULTY_EXPERT
