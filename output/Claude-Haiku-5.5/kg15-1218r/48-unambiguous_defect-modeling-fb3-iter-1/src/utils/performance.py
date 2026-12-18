"""Algorithm benchmarking and maze complexity evaluation."""

from __future__ import annotations

import numbers

import numpy as np

from algorithms.grid_utils import (
    bfs_distances,
    check_matrix,
    check_point,
    open_neighbors,
)
from path_finder import SUPPORTED_ALGORITHMS, PathFinder

DISPLAY_NAMES = {"dfs": "DFS", "bfs": "BFS", "astar": "A*"}


def _display(name):
    return DISPLAY_NAMES.get(name, name.upper())


class PerformanceAnalyzer:
    """Benchmark pathfinding algorithms on a maze.

    Attributes:
        iterations: default number of timed iterations per algorithm.
        algorithms: default list of algorithm names.
    """

    def __init__(self, path_finder=None, iterations=3, algorithms=None):
        self.path_finder = path_finder if path_finder is not None else PathFinder()
        self.iterations = iterations
        self.algorithms = list(algorithms) if algorithms else list(SUPPORTED_ALGORITHMS)

    def compare_algorithms(self, maze_matrix, start_point, end_point,
                           algorithms=None, iterations=3):
        """Benchmark several algorithms and build a comparison report.

        Returns:
            dict with success, error, time_statistics, explored_node_comparison,
            path_length_comparison, found_solution, recommendation and
            recommendations (list[str]).
        """
        if algorithms is None:
            algorithms = list(SUPPORTED_ALGORITHMS)
        if isinstance(algorithms, str):
            algorithms = [algorithms]
        if isinstance(iterations, bool) or not isinstance(iterations, numbers.Integral) or iterations < 1:
            return self._error("iterations must be a positive integer")
        names = []
        for algorithm in algorithms:
            key = algorithm.lower() if isinstance(algorithm, str) else str(algorithm)
            if key not in SUPPORTED_ALGORITHMS:
                return self._error(f"unsupported algorithm '{algorithm}'")
            if key not in names:
                names.append(key)
        if not names:
            return self._error("no algorithms given for comparison")

        times, explored, lengths, found = {}, {}, {}, {}
        for name in names:
            durations = []
            last = None
            for _ in range(int(iterations)):
                result = self.path_finder.solve(name, maze_matrix, start_point, end_point)
                if not result.get("success"):
                    return self._error(result.get("error") or "search failed")
                durations.append(result["search_time"])
                last = result
            times[name] = {
                "mean": sum(durations) / len(durations),
                "min": min(durations),
                "max": max(durations),
                "iterations": int(iterations),
            }
            explored[name] = last["explored_nodes_count"]
            lengths[name] = last["path_length"]
            found[name] = last["found_solution"]

        recommendations = self._recommend(names, times, explored, lengths, found)
        return {
            "success": True,
            "error": None,
            "time_statistics": times,
            "explored_node_comparison": explored,
            "path_length_comparison": lengths,
            "found_solution": found,
            "recommendation": recommendations[0],
            "recommendations": recommendations,
        }

    @staticmethod
    def _recommend(names, times, explored, lengths, found):
        found_names = [n for n in names if found[n]]
        if not found_names:
            return ["No algorithm found a path; check start/end points and maze connectivity."]

        recs = []
        shortest = min(lengths[n] for n in found_names)
        optimal = [n for n in found_names if lengths[n] == shortest]
        fastest = min(found_names, key=lambda n: times[n]["mean"])
        fewest = min(found_names, key=lambda n: explored[n])

        if "astar" in optimal:
            best = "astar"
        else:
            best = min(optimal, key=lambda n: explored[n])
        recs.append(
            f"Recommended algorithm: {_display(best)} (optimal path length {shortest}, "
            f"{explored[best]} nodes explored)."
        )
        recs.append(
            f"Fastest mean search time: {_display(fastest)} ({times[fastest]['mean']:.6f}s)."
        )
        recs.append(f"Fewest nodes explored: {_display(fewest)} ({explored[fewest]} nodes).")
        recs.append(
            f"Shortest path length found: {shortest} by "
            f"{', '.join(_display(x) for x in optimal)}."
        )
        if "dfs" in found_names and "dfs" not in optimal:
            recs.append("DFS path is longer than optimal; use DFS only when any valid path is sufficient.")
        if "bfs" in found_names and "astar" in found_names and explored["astar"] < explored["bfs"]:
            recs.append("A* explored fewer nodes than BFS; prefer A* for large or complex mazes.")
        return recs

    @staticmethod
    def _error(message):
        return {
            "success": False,
            "error": message,
            "time_statistics": {},
            "explored_node_comparison": {},
            "path_length_comparison": {},
            "found_solution": {},
            "recommendation": "",
            "recommendations": [],
        }


class ComplexityEvaluator:
    """Assess structural complexity of a maze.

    Attributes:
        weights: scoring weights for path length, branch points, dead ends and open cells.
    """

    DEFAULT_WEIGHTS = {
        "path_length": 1.0,
        "branch_points": 2.0,
        "dead_ends": 1.0,
        "open_cells": 0.05,
    }

    def __init__(self, weights=None):
        self.weights = dict(self.DEFAULT_WEIGHTS)
        if weights:
            self.weights.update(weights)

    def evaluate(self, maze_matrix, start_point=None, end_point=None):
        """Compute complexity metrics.

        The start defaults to the first open cell in row-major order and the
        end defaults to the cell farthest from the start.

        Returns:
            dict with success, error, complexity_score, path_length,
            branch_points, dead_ends, open_cells, rows, cols, difficulty_level.
        """
        arr, errors = check_matrix(maze_matrix)
        if errors:
            return self._error("; ".join(errors))
        rows, cols = arr.shape
        open_cells = [(int(r), int(c)) for r, c in np.argwhere(arr == 0)]
        if not open_cells:
            return self._error("maze has no open cells")

        if start_point is None:
            start = open_cells[0]
        else:
            start, point_errors = check_point(start_point, arr.shape, "start_point")
            if point_errors or arr[start] == 1:
                return self._error("; ".join(point_errors) or "start_point is a wall cell")

        distances = bfs_distances(arr, start)
        if end_point is None:
            end = max(distances, key=lambda cell: distances[cell])
        else:
            end, point_errors = check_point(end_point, arr.shape, "end_point")
            if point_errors or arr[end] == 1:
                return self._error("; ".join(point_errors) or "end_point is a wall cell")
            if end not in distances:
                return self._error("end_point is not reachable from start_point")

        path_length = distances[end] + 1
        branch_points = 0
        dead_ends = 0
        for cell in open_cells:
            degree = sum(1 for _ in open_neighbors(arr, *cell))
            if degree >= 3:
                branch_points += 1
            elif degree == 1:
                dead_ends += 1

        w = self.weights
        score = round(
            w["path_length"] * path_length
            + w["branch_points"] * branch_points
            + w["dead_ends"] * dead_ends
            + w["open_cells"] * len(open_cells),
            2,
        )
        return {
            "success": True,
            "error": None,
            "complexity_score": float(score),
            "path_length": int(path_length),
            "branch_points": int(branch_points),
            "dead_ends": int(dead_ends),
            "open_cells": len(open_cells),
            "rows": int(rows),
            "cols": int(cols),
            "difficulty_level": self._difficulty(score),
        }

    @staticmethod
    def _difficulty(score):
        if score < 50:
            return "easy"
        if score < 150:
            return "medium"
        if score < 300:
            return "hard"
        return "expert"

    @staticmethod
    def _error(message):
        return {
            "success": False,
            "error": message,
            "complexity_score": 0.0,
            "path_length": 0,
            "branch_points": 0,
            "dead_ends": 0,
            "open_cells": 0,
            "rows": 0,
            "cols": 0,
            "difficulty_level": "unknown",
        }
