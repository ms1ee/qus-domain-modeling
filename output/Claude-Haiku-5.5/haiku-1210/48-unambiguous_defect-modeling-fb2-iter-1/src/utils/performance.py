"""Performance analysis: algorithm comparison and maze complexity evaluation."""

import math
import statistics

import numpy as np

from algorithms.common import check_maze_format, is_plain_int, parse_point, validate_search_inputs
from path_finder import PathFinder, SUPPORTED_ALGORITHMS, normalize_algorithm_name

DEFAULT_ITERATIONS = 5
# (upper bound of score, label); scores at or above the last bound are "expert".
DIFFICULTY_LEVELS = ((50.0, "easy"), (80.0, "medium"), (120.0, "hard"))


class PerformanceAnalyzer:
    """Compares pathfinding algorithms on a maze."""

    def __init__(self, iterations=DEFAULT_ITERATIONS):
        self.iterations = iterations
        self.path_finder = PathFinder()

    def compare_algorithms(self, maze_matrix, start_point, end_point, algorithms, iterations):
        """Run each algorithm several times and build a comparison report.

        Returns dict with success, error, algorithms, iterations,
        time_statistics {alg: {mean, min, max, total}}, explored_node_comparison,
        path_length_comparison, found_solution, recommendations (list[str]).
        """
        if algorithms is None:
            algorithms = list(SUPPORTED_ALGORITHMS)
        if isinstance(algorithms, str) or not isinstance(algorithms, (list, tuple)) or not algorithms:
            return self._error("algorithms must be a non-empty list of algorithm names")

        names = []
        for algorithm in algorithms:
            key = normalize_algorithm_name(algorithm)
            if key is None:
                return self._error(
                    f"unsupported algorithm {algorithm!r}; supported: {', '.join(SUPPORTED_ALGORITHMS)}"
                )
            if key not in names:
                names.append(key)

        runs = self.iterations if iterations is None else iterations
        if not is_plain_int(runs) or runs < 1:
            return self._error("iterations must be a positive integer")

        try:
            maze, start, end = validate_search_inputs(maze_matrix, start_point, end_point)
        except ValueError as exc:
            return self._error(str(exc))

        time_stats, explored, lengths, found = {}, {}, {}, {}
        for name in names:
            times = []
            last = None
            for _ in range(runs):
                result = self.path_finder.solve(name, maze, start, end)
                if result["error"]:
                    return self._error(result["error"])
                times.append(result["search_time"])
                last = result
            time_stats[name] = {
                "mean": statistics.mean(times),
                "min": min(times),
                "max": max(times),
                "total": sum(times),
            }
            explored[name] = last["explored_nodes_count"]
            lengths[name] = last["path_length"]
            found[name] = last["found_solution"]

        return {
            "success": True,
            "error": None,
            "algorithms": names,
            "iterations": runs,
            "time_statistics": time_stats,
            "explored_node_comparison": explored,
            "path_length_comparison": lengths,
            "found_solution": found,
            "recommendations": self._recommend(names, time_stats, explored, lengths, found),
        }

    @staticmethod
    def _recommend(names, time_stats, explored, lengths, found):
        solved = [n for n in names if found[n]]
        if not solved:
            return [
                "No tested algorithm found a path; check that start and end lie in the same open region."
            ]

        recommendations = []
        fastest = min(solved, key=lambda n: time_stats[n]["mean"])
        recommendations.append(
            f"Fastest average search time: '{fastest}' ({time_stats[fastest]['mean'] * 1000:.4f} ms)."
        )
        fewest = min(solved, key=lambda n: explored[n])
        recommendations.append(f"Fewest explored nodes: '{fewest}' ({explored[fewest]} nodes).")

        shortest = min(lengths[n] for n in solved)
        optimal = [n for n in solved if lengths[n] == shortest]
        suboptimal = [n for n in solved if lengths[n] > shortest]
        recommendations.append(
            f"Shortest path length found: {shortest} cells; optimal algorithms: {', '.join(optimal)}."
        )
        if suboptimal:
            recommendations.append(
                f"Non-optimal paths from: {', '.join(suboptimal)}; "
                "prefer 'bfs' or 'astar' when the shortest path matters."
            )
        best = min(optimal, key=lambda n: (explored[n], time_stats[n]["mean"]))
        recommendations.append(
            f"Recommended algorithm: '{best}' (optimal path with the fewest explored nodes "
            "among optimal solvers)."
        )
        if "astar" in explored and "bfs" in explored and explored["bfs"] > 0:
            ratio = explored["astar"] / explored["bfs"] * 100.0
            recommendations.append(f"A* explored {ratio:.1f}% of the nodes explored by BFS.")
        return recommendations

    @staticmethod
    def _error(message):
        return {"success": False, "error": message, "recommendations": []}


class ComplexityEvaluator:
    """Scores maze complexity from size, branch points, dead ends and path length."""

    scoring_method = (
        "10*log2(open_cells+1)*(1+0.5*branch_ratio+0.5*dead_end_ratio)+0.5*path_length"
    )

    def evaluate(self, maze_matrix, start_point=None, end_point=None):
        """Assess a maze.

        Default start is the first open cell and default end is the last open
        cell in row-major order. Returns dict with success, error,
        complexity_score, path_length, branch_points, dead_ends,
        difficulty_level, open_cells, shape, reachable, start_point, end_point.
        """
        arr, error = check_maze_format(maze_matrix)
        if error:
            return self._error(error)

        rows, cols = arr.shape
        open_mask = arr == PATH_VALUE
        open_cells = int(np.count_nonzero(open_mask))
        if open_cells == 0:
            return self._error("maze contains no open cells")

        padded = np.pad(open_mask.astype(np.int32), 1)
        degree = (
            padded[:-2, 1:-1] + padded[2:, 1:-1] + padded[1:-1, :-2] + padded[1:-1, 2:]
        )
        branch_points = int(np.count_nonzero(open_mask & (degree >= 3)))
        dead_ends = int(np.count_nonzero(open_mask & (degree == 1)))

        positions = np.argwhere(open_mask)
        try:
            if start_point is None:
                start = (int(positions[0][0]), int(positions[0][1]))
            else:
                start = parse_point(start_point, rows, cols, "start_point")
            if end_point is None:
                end = (int(positions[-1][0]), int(positions[-1][1]))
            else:
                end = parse_point(end_point, rows, cols, "end_point")
        except ValueError as exc:
            return self._error(str(exc))

        result = PathFinder().solve("bfs", arr, list(start), list(end))
        if result["error"]:
            return self._error(result["error"])
        reachable = bool(result["found_solution"])
        path_steps = result["path_length"] - 1 if reachable else 0

        branch_ratio = branch_points / open_cells
        dead_ratio = dead_ends / open_cells
        score = (
            10.0 * math.log2(open_cells + 1) * (1.0 + 0.5 * branch_ratio + 0.5 * dead_ratio)
            + 0.5 * path_steps
        )
        score = round(score, 2)

        difficulty = "expert"
        for limit, label in DIFFICULTY_LEVELS:
            if score < limit:
                difficulty = label
                break

        return {
            "success": True,
            "error": None,
            "complexity_score": float(score),
            "path_length": int(path_steps),
            "branch_points": branch_points,
            "dead_ends": dead_ends,
            "difficulty_level": difficulty,
            "open_cells": open_cells,
            "shape": [rows, cols],
            "reachable": reachable,
            "start_point": [start[0], start[1]],
            "end_point": [end[0], end[1]],
            "scoring_method": self.scoring_method,
        }

    @staticmethod
    def _error(message):
        return {"success": False, "error": message}
