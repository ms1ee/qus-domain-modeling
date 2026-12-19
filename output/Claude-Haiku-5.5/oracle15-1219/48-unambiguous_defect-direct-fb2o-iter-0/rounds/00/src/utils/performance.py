"""Algorithm performance comparison and maze complexity evaluation."""

import time

import numpy as np

from algorithms.bfs_solver import solve_bfs
from config import COMPLEXITY_WEIGHTS, DEFAULT_DIFFICULTY, DIFFICULTY_LEVELS, DEFAULT_ITERATIONS, MOVES, PATH
from maze_validator import coerce_matrix, validate_points
from path_finder import PathFinder, normalize_solver_name


class PerformanceAnalyzer:
    """Runs and compares path-finding algorithms and evaluates maze complexity."""

    def __init__(self):
        self._finder = PathFinder()

    def compare_algorithms(self, maze_matrix, start_point, end_point, algorithms, iterations=DEFAULT_ITERATIONS):
        """Benchmark several solvers on one maze.

        Returns dict with keys: success, error, iterations, algorithms, results,
        time_comparison, explored_nodes_comparison, path_length_comparison,
        recommendations (list[str]).
        """
        if isinstance(iterations, bool) or not isinstance(iterations, (int, np.integer)) or iterations < 1:
            return self._error("iterations must be a positive integer")
        if isinstance(algorithms, str) or not isinstance(algorithms, (list, tuple)) or not algorithms:
            return self._error("algorithms must be a non-empty list of solver names")

        names = []
        for alg in algorithms:
            name = normalize_solver_name(alg)
            if name is None:
                return self._error(f"unsupported algorithm {alg!r}; choose from dfs, bfs, astar")
            if name not in names:
                names.append(name)

        if start_point is None or end_point is None:
            return self._error("start_point and end_point are required")
        arr, errors = coerce_matrix(maze_matrix)
        if errors:
            return self._error("invalid maze: " + "; ".join(errors))
        start, end, errors = validate_points(arr, start_point, end_point)
        if errors:
            return self._error("invalid input: " + "; ".join(errors))

        results = {}
        for name in names:
            times, explored, lengths, found_flags = [], [], [], []
            for _ in range(int(iterations)):
                outcome = self._finder.solve(name, arr, list(start), list(end))
                if outcome["error"]:
                    return self._error(outcome["error"])
                times.append(outcome["search_time"])
                explored.append(outcome["explored_nodes_count"])
                lengths.append(outcome["path_length"])
                found_flags.append(outcome["found_solution"])
            results[name] = {
                "found_solution": all(found_flags),
                "avg_search_time": float(np.mean(times)),
                "min_search_time": float(np.min(times)),
                "max_search_time": float(np.max(times)),
                "avg_explored_nodes": float(np.mean(explored)),
                "path_length": int(lengths[-1]),
            }

        return {
            "success": True,
            "error": None,
            "iterations": int(iterations),
            "algorithms": names,
            "results": results,
            "time_comparison": {n: results[n]["avg_search_time"] for n in names},
            "explored_nodes_comparison": {n: results[n]["avg_explored_nodes"] for n in names},
            "path_length_comparison": {n: results[n]["path_length"] for n in names},
            "recommendations": self._recommendations(results),
        }

    @staticmethod
    def _recommendations(results):
        found = {n: r for n, r in results.items() if r["found_solution"]}
        if not found:
            return ["No algorithm found a path; verify start/end reachability and maze connectivity."]

        recs = []
        fastest = min(found, key=lambda n: found[n]["avg_search_time"])
        recs.append(f"Fastest algorithm: {fastest} (avg {found[fastest]['avg_search_time']:.6f} s)")

        fewest = min(found, key=lambda n: found[n]["avg_explored_nodes"])
        recs.append(f"Fewest explored nodes: {fewest} (avg {found[fewest]['avg_explored_nodes']:.1f})")

        min_len = min(r["path_length"] for r in found.values())
        optimal = [n for n in found if found[n]["path_length"] == min_len]
        recs.append(f"Shortest path length {min_len} found by: {', '.join(optimal)}")

        if "dfs" in found and found["dfs"]["path_length"] > min_len:
            recs.append(
                "DFS path is longer than optimal; use DFS for quick single-path search with low memory."
            )
        if "bfs" in found and "astar" in found:
            bfs_ex = found["bfs"]["avg_explored_nodes"]
            astar_ex = found["astar"]["avg_explored_nodes"]
            if bfs_ex > 0 and astar_ex < bfs_ex:
                saving = 100.0 * (1 - astar_ex / bfs_ex)
                recs.append(
                    f"A* explored {saving:.1f}% fewer nodes than BFS; prefer A* for large or complex mazes."
                )

        recommended = min(
            optimal,
            key=lambda n: (found[n]["avg_explored_nodes"], found[n]["avg_search_time"]),
        )
        recs.append(
            f"Recommended algorithm: {recommended} (optimal path with fewest explored nodes among optimal solvers)"
        )
        return recs

    def evaluate_complexity(self, maze_matrix, start_point=None, end_point=None):
        """Compute structural statistics and a complexity score for a maze.

        Defaults: start is the first open cell and end is the last open cell
        in row-major order.

        Returns dict with keys: success, error, complexity_score, difficulty,
        statistics (path_length, branch_points, dead_ends, open_cells,
        wall_cells, shape), assessment.
        """
        arr, errors = coerce_matrix(maze_matrix)
        if errors:
            return self._complexity_error("invalid maze: " + "; ".join(errors))
        start, end, errors = validate_points(arr, start_point, end_point)
        if errors:
            return self._complexity_error("invalid input: " + "; ".join(errors))

        open_mask = arr == PATH
        if not open_mask.any():
            return self._complexity_error("maze contains no open path cells")
        open_coords = np.argwhere(open_mask)
        if start is None:
            start = (int(open_coords[0][0]), int(open_coords[0][1]))
        if end is None:
            end = (int(open_coords[-1][0]), int(open_coords[-1][1]))

        padded = np.pad(open_mask.astype(np.int32), 1)
        neighbours = (
            padded[:-2, 1:-1] + padded[2:, 1:-1] + padded[1:-1, :-2] + padded[1:-1, 2:]
        )
        branch_points = int(np.sum(open_mask & (neighbours >= 3)))
        dead_ends = int(np.sum(open_mask & (neighbours == 1)))

        solved = solve_bfs(arr, start, end)
        path_length = int(solved["path_length"]) if solved["found"] else 0

        weights = COMPLEXITY_WEIGHTS
        score = (
            weights["path_length"] * path_length
            + weights["branch_points"] * branch_points
            + weights["dead_ends"] * dead_ends
        )
        score = round(float(score), 2)
        difficulty = DEFAULT_DIFFICULTY
        for threshold, label in DIFFICULTY_LEVELS:
            if score <= threshold:
                difficulty = label
                break

        statistics = {
            "shape": [int(arr.shape[0]), int(arr.shape[1])],
            "path_length": path_length,
            "branch_points": branch_points,
            "dead_ends": dead_ends,
            "open_cells": int(np.sum(open_mask)),
            "wall_cells": int(np.sum(~open_mask)),
            "start_point": [int(start[0]), int(start[1])],
            "end_point": [int(end[0]), int(end[1])],
            "path_found": bool(solved["found"]),
        }
        assessment = (
            f"Maze {arr.shape[0]}x{arr.shape[1]} rated '{difficulty}' with complexity score {score}: "
            f"path length {path_length}, {branch_points} branch points, {dead_ends} dead ends."
        )
        return {
            "success": True,
            "error": None,
            "complexity_score": score,
            "difficulty": difficulty,
            "statistics": statistics,
            "assessment": assessment,
        }

    @staticmethod
    def _error(message):
        return {
            "success": False,
            "error": message,
            "iterations": 0,
            "algorithms": [],
            "results": {},
            "time_comparison": {},
            "explored_nodes_comparison": {},
            "path_length_comparison": {},
            "recommendations": [],
        }

    @staticmethod
    def _complexity_error(message):
        return {
            "success": False,
            "error": message,
            "complexity_score": None,
            "difficulty": None,
            "statistics": {},
            "assessment": message,
        }
