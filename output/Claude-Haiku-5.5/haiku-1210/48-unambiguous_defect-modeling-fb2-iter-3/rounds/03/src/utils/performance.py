"""Algorithm performance comparison and maze complexity evaluation."""

import math
import numbers
import statistics

import numpy as np

from config import (
    DEFAULT_ALGORITHMS,
    DEFAULT_ITERATIONS,
    DIFFICULTY_THRESHOLDS,
    EXPERT_LABEL,
    MAX_ITERATIONS,
    PATH_VALUE,
)
from maze_validator import MazeValidator
from path_finder import ALGORITHM_NAMES, PathFinder, normalize_algorithm_name
from utils.grid_utils import bfs_distances, check_search_inputs

ALGORITHM_DISPLAY_NAMES = {"dfs": "DFS", "bfs": "BFS", "astar": "A* (astar)"}


class PerformanceAnalyzer:
    """Compares pathfinding algorithms and evaluates maze complexity.

    Attributes:
        iterations: Default number of timed runs per algorithm.
    """

    def __init__(self, iterations=DEFAULT_ITERATIONS):
        self.iterations = self._check_iterations(iterations)
        self.path_finder = PathFinder()

    @staticmethod
    def _check_iterations(iterations):
        if isinstance(iterations, bool) or not isinstance(iterations, numbers.Integral):
            raise TypeError("iterations must be an integer")
        iterations = int(iterations)
        if not 1 <= iterations <= MAX_ITERATIONS:
            raise ValueError(f"iterations must be between 1 and {MAX_ITERATIONS}")
        return iterations

    def compare_algorithms(self, maze_matrix, start_point, end_point,
                           algorithms=None, iterations=None):
        """Run each algorithm several times and build a comparison report.

        Returns:
            dict: success, error, iterations, results (per algorithm statistics),
                  report (text), recommended_algorithm, recommendations (list[str]).
        """
        def fail(message):
            return {"success": False, "error": message, "iterations": None, "results": {},
                    "report": "", "recommended_algorithm": None,
                    "recommendations": [f"Comparison not performed: {message}"]}

        if iterations is None:
            iterations = self.iterations
        try:
            iterations = self._check_iterations(iterations)
        except (TypeError, ValueError) as exc:
            return fail(str(exc))
        if algorithms is None:
            algorithms = list(DEFAULT_ALGORITHMS)
        if isinstance(algorithms, str) or not isinstance(algorithms, (list, tuple)) \
                or not algorithms:
            return fail("algorithms must be a non-empty list of algorithm names")
        names = []
        for algo in algorithms:
            key = normalize_algorithm_name(algo)
            if key is None:
                return fail(f"unknown algorithm {algo!r}; choose from {list(ALGORITHM_NAMES)}")
            if key not in names:
                names.append(key)
        try:
            check_search_inputs(maze_matrix, start_point, end_point)
        except (TypeError, ValueError) as exc:
            return fail(str(exc))

        results = {}
        for algo in names:
            times, explored, last = [], [], None
            for _ in range(iterations):
                last = self.path_finder.solve(algo, maze_matrix, start_point, end_point)
                times.append(last["search_time"])
                explored.append(last["explored_nodes_count"])
            results[algo] = {
                "found_solution": bool(last["found_solution"]),
                "average_search_time": statistics.mean(times),
                "min_search_time": min(times),
                "max_search_time": max(times),
                "average_nodes_explored": statistics.mean(explored),
                "path_length": int(last["path_length"]),
            }

        recommendations, best = self._recommend(results)
        return {
            "success": True,
            "error": None,
            "iterations": iterations,
            "results": results,
            "report": self._format_report(results),
            "recommended_algorithm": best,
            "recommendations": recommendations,
        }

    @staticmethod
    def _summary_lines(results):
        lines = []
        for algo, res in results.items():
            label = ALGORITHM_DISPLAY_NAMES.get(algo, algo)
            if res["found_solution"]:
                lines.append(
                    f"Summary: {label} found a path of length {res['path_length']}, exploring "
                    f"{res['average_nodes_explored']:.1f} nodes on average in "
                    f"{res['average_search_time']:.6f} s."
                )
            else:
                lines.append(f"Summary: {label} did not find a path.")
        return lines

    @staticmethod
    def _recommend(results):
        found = {a: r for a, r in results.items() if r["found_solution"]}
        summaries = PerformanceAnalyzer._summary_lines(results)
        if not found:
            return (["No algorithm found a path between start_point and end_point; "
                     "check the maze connectivity."] + summaries, None)
        recs = []
        min_len = min(r["path_length"] for r in found.values())
        optimal = {a: r for a, r in found.items() if r["path_length"] == min_len}
        best = min(optimal, key=lambda a: (optimal[a]["average_nodes_explored"],
                                           optimal[a]["average_search_time"]))
        recs.append(
            f"Recommended: use '{best}' ({ALGORITHM_DISPLAY_NAMES.get(best, best)}) - it returns "
            f"a path of length {min_len} (shortest among tested algorithms) with the fewest "
            f"explored nodes ({optimal[best]['average_nodes_explored']:.1f}) among optimal solvers."
        )
        fastest = min(found, key=lambda a: found[a]["average_search_time"])
        recs.append(
            f"Fastest average search time: '{fastest}' "
            f"({found[fastest]['average_search_time']:.6f} s)."
        )
        for algo, res in found.items():
            if res["path_length"] > min_len:
                recs.append(
                    f"'{algo}' returned a path of length {res['path_length']}, longer than the "
                    f"optimal {min_len}; avoid it when the shortest path is required."
                )
        for algo, res in results.items():
            if not res["found_solution"]:
                recs.append(f"'{algo}' did not find a path.")
        return recs + summaries, best

    @staticmethod
    def _format_report(results):
        lines = [f"{'algorithm':<10}{'avg_time(s)':>14}{'avg_explored':>16}{'path_length':>14}"]
        for algo, res in results.items():
            lines.append(
                f"{algo:<10}{res['average_search_time']:>14.6f}"
                f"{res['average_nodes_explored']:>16.1f}{res['path_length']:>14d}"
            )
        return "\n".join(lines)

    def evaluate_complexity(self, maze_matrix):
        """Compute structural statistics and a complexity score for a maze.

        The score is sqrt(open_cells) * (1 + junction_ratio) + 0.1 * path_length, where
        junction_ratio = (branch_points + dead_ends) / open_cells and path_length is the
        longest shortest path (double-sweep BFS approximation of the maze diameter).

        Returns:
            dict: success, error, complexity_score, path_length, branch_points,
                  dead_ends, difficulty_level, open_cells, shape.
        """
        errors = MazeValidator.check_structure(maze_matrix)
        if errors:
            return {"success": False, "error": "; ".join(errors)}
        maze = np.asarray(maze_matrix).astype(np.uint8)
        open_mask = maze == PATH_VALUE
        open_cells = int(np.count_nonzero(open_mask))
        if open_cells == 0:
            return {"success": False, "error": "maze has no open path cells"}

        padded = np.pad(open_mask.astype(np.int32), 1)
        degree = (padded[:-2, 1:-1] + padded[2:, 1:-1]
                  + padded[1:-1, :-2] + padded[1:-1, 2:])
        branch_points = int(np.count_nonzero(open_mask & (degree >= 3)))
        dead_ends = int(np.count_nonzero(open_mask & (degree == 1)))

        first = np.argwhere(open_mask)[0]
        dist_first = bfs_distances(maze, (int(first[0]), int(first[1])))
        far = np.unravel_index(int(np.argmax(dist_first)), dist_first.shape)
        dist_far = bfs_distances(maze, (int(far[0]), int(far[1])))
        path_length = int(dist_far.max())

        junction_ratio = (branch_points + dead_ends) / open_cells
        score = round(math.sqrt(open_cells) * (1.0 + junction_ratio) + 0.1 * path_length, 2)
        difficulty = EXPERT_LABEL
        for bound, label in DIFFICULTY_THRESHOLDS:
            if score < bound:
                difficulty = label
                break

        return {
            "success": True,
            "error": None,
            "complexity_score": float(score),
            "path_length": path_length,
            "branch_points": branch_points,
            "dead_ends": dead_ends,
            "difficulty_level": difficulty,
            "open_cells": open_cells,
            "shape": [int(maze.shape[0]), int(maze.shape[1])],
        }
