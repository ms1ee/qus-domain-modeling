"""Performance comparison and maze complexity evaluation."""

from __future__ import annotations

import statistics
import tracemalloc

import numpy as np

from algorithms.base import parse_point
from maze_validator import check_maze_format
from path_finder import PathFinder

SUPPORTED_ALGORITHMS = ("dfs", "bfs", "astar")

SPACE_NOTES = {
    "dfs": "O(V) worst case (explicit stack and visited matrix)",
    "bfs": "O(V) worst case (queue, parent map and visited matrix)",
    "astar": "O(V) worst case (open set, g-score map and visited matrix)",
}


def _failure(message):
    return {
        "success": False,
        "error": message,
        "recommendations": [],
    }


class PerformanceAnalyzer:
    """Compares pathfinding algorithms on a maze."""

    def __init__(self, iterations=3):
        self.iterations = iterations
        self.finder = PathFinder()

    def compare_algorithms(self, maze_matrix, start_point, end_point, algorithms=None, iterations=None) -> dict:
        """Compare algorithms on one maze.

        Returns:
            dict with keys success, error, time_statistics,
            explored_node_comparison, path_length_comparison,
            space_complexity, recommendations (list[str]) and report (str).
        """
        try:
            return self._compare(maze_matrix, start_point, end_point, algorithms, iterations)
        except Exception as exc:  # defensive: never crash the caller
            return _failure(f"performance analysis failed: {exc}")

    def _compare(self, maze_matrix, start_point, end_point, algorithms, iterations):
        errors = check_maze_format(maze_matrix)
        if errors:
            return _failure("; ".join(errors))
        try:
            start = parse_point(start_point, "start_point")
            end = parse_point(end_point, "end_point")
        except ValueError as exc:
            return _failure(str(exc))

        if algorithms is None:
            algorithms = list(SUPPORTED_ALGORITHMS)
        if isinstance(algorithms, str):
            algorithms = [algorithms]
        names = []
        for algo in algorithms:
            key = str(algo).lower()
            if key not in SUPPORTED_ALGORITHMS:
                return _failure(f"unsupported algorithm {algo!r}; expected one of {SUPPORTED_ALGORITHMS}")
            if key not in names:
                names.append(key)
        if not names:
            return _failure("no algorithms given to compare")

        runs = self.iterations if iterations is None else iterations
        if isinstance(runs, bool) or not isinstance(runs, int) or runs < 1:
            return _failure("iterations must be a positive integer")

        results = {}
        time_stats = {}
        explored = {}
        lengths = {}
        space = {}
        for name in names:
            times = []
            counts = []
            last = None
            for _ in range(runs):
                last = self.finder.solve(name, maze_matrix, start, end)
                if last["error"]:
                    return _failure(last["error"])
                times.append(last["search_time"])
                counts.append(last["explored_nodes_count"])
            results[name] = last
            time_stats[name] = {
                "mean_s": float(statistics.fmean(times)),
                "min_s": float(min(times)),
                "max_s": float(max(times)),
                "std_s": float(statistics.pstdev(times)) if len(times) > 1 else 0.0,
            }
            explored[name] = float(statistics.fmean(counts))

            was_tracing = tracemalloc.is_tracing()
            if not was_tracing:
                tracemalloc.start()
            tracemalloc.reset_peak()
            self.finder.solve(name, maze_matrix, start, end)
            _, peak = tracemalloc.get_traced_memory()
            if not was_tracing:
                tracemalloc.stop()
            space[name] = {"peak_memory_bytes": int(peak), "auxiliary_space": SPACE_NOTES[name]}

            lengths[name] = last["path_length"] if last["found_solution"] else None

        found = [n for n in names if results[n]["found_solution"]]
        shortest = min((lengths[n] for n in found), default=None)
        bfs_ratio = {}
        for name in names:
            ratio = None
            if "bfs" in names and explored.get("bfs", 0) > 0:
                ratio = explored[name] / explored["bfs"]
            bfs_ratio[name] = ratio

        explored_comparison = {
            name: {"mean_explored": explored[name], "ratio_vs_bfs": bfs_ratio[name]}
            for name in names
        }
        length_comparison = {
            name: {
                "found": results[name]["found_solution"],
                "path_length": lengths[name],
                "difference_from_shortest": (
                    lengths[name] - shortest
                    if lengths[name] is not None and shortest is not None
                    else None
                ),
            }
            for name in names
        }

        recommendations = self._recommend(names, found, shortest, lengths, explored, time_stats)
        report_lines = [
            f"Performance comparison ({runs} iteration(s)) from {list(start)} to {list(end)}",
        ]
        for name in names:
            report_lines.append(
                f"  {name:>5}: time={time_stats[name]['mean_s'] * 1000:.3f} ms, "
                f"explored={explored[name]:.1f}, "
                f"path_length={lengths[name] if lengths[name] is not None else 'n/a'}"
            )
        report_lines.extend(f"Recommendation: {text}" for text in recommendations)

        return {
            "success": True,
            "error": None,
            "iterations": runs,
            "algorithms": names,
            "time_statistics": time_stats,
            "explored_node_comparison": explored_comparison,
            "path_length_comparison": length_comparison,
            "space_complexity": space,
            "recommendations": recommendations,
            "report": "\n".join(report_lines),
        }

    @staticmethod
    def _recommend(names, found, shortest, lengths, explored, time_stats):
        recs = []
        if not found:
            recs.append("No algorithm found a path; check that start and end points are connected.")
            return recs

        optimal = [n for n in found if lengths[n] == shortest]
        recs.append(
            f"Shortest path on this maze has {shortest} nodes; optimal algorithm(s): "
            f"{', '.join(optimal)}."
        )
        fastest = min(found, key=lambda n: time_stats[n]["mean_s"])
        recs.append(
            f"Fastest on this maze: {fastest} "
            f"(mean {time_stats[fastest]['mean_s'] * 1000:.3f} ms)."
        )
        if "bfs" in optimal:
            recs.append(
                "BFS guarantees the shortest path; use it when the shortest route is required, "
                "especially in mazes with multiple routes."
            )
        if "astar" in optimal and "bfs" in found and explored.get("bfs", 0) > 0:
            ratio = explored["astar"] / explored["bfs"]
            if ratio <= 0.8:
                recs.append(
                    f"A* finds an optimal path while exploring {ratio * 100:.1f}% of the nodes "
                    f"explored by BFS; recommended for large or complex mazes."
                )
            else:
                recs.append(
                    f"A* explores {ratio * 100:.1f}% of the nodes explored by BFS on this maze; "
                    f"the heuristic gives limited pruning here, so BFS and A* perform comparably."
                )
        if "dfs" in found and shortest is not None and lengths["dfs"] is not None:
            if lengths["dfs"] > shortest:
                extra = (lengths["dfs"] - shortest) / shortest * 100
                recs.append(
                    f"DFS path is {extra:.1f}% longer than optimal; use DFS only when any valid "
                    f"path is sufficient, as it uses little memory."
                )
            else:
                recs.append(
                    "DFS found an optimal path on this maze, but this is not guaranteed in general."
                )
        return recs


class ComplexityEvaluator:
    """Computes complexity metrics and a score for a maze."""

    def __init__(self, maze_matrix=None):
        self.maze_matrix = maze_matrix
        self.finder = PathFinder()

    def evaluate(self, maze_matrix=None, start_point=None, end_point=None) -> dict:
        """Evaluate a maze.

        The complexity score is 0.5 * path_length + branch_points + dead_ends.
        Difficulty: Easy < 30, Medium < 80, Hard < 150, otherwise Expert.
        If start/end are not given, the first and last open cells in
        row-major order are used.

        Returns:
            dict with keys success, error, complexity_score, path_length,
            branch_points, dead_ends, difficulty_level, open_cells, shape.
        """
        try:
            return self._evaluate(maze_matrix, start_point, end_point)
        except Exception as exc:  # defensive: never crash the caller
            return {"success": False, "error": f"evaluation failed: {exc}"}

    def _evaluate(self, maze_matrix, start_point, end_point):
        matrix = maze_matrix if maze_matrix is not None else self.maze_matrix
        errors = check_maze_format(matrix)
        if errors:
            return {"success": False, "error": "; ".join(errors)}
        open_grid = matrix == 0
        if not open_grid.any():
            return {"success": False, "error": "maze contains no open path cells"}

        open_cells = np.argwhere(open_grid)
        if start_point is None:
            start = tuple(int(v) for v in open_cells[0])
        else:
            start = parse_point(start_point, "start_point")
        if end_point is None:
            end = tuple(int(v) for v in open_cells[-1])
        else:
            end = parse_point(end_point, "end_point")

        padded = np.pad(open_grid.astype(np.int32), 1, constant_values=0)
        degree = (
            padded[:-2, 1:-1] + padded[2:, 1:-1] + padded[1:-1, :-2] + padded[1:-1, 2:]
        )
        open_degree = degree[open_grid]
        branch_points = int(np.count_nonzero(open_degree >= 3))
        dead_ends = int(np.count_nonzero(open_degree == 1))

        result = self.finder.solve("bfs", matrix, start, end)
        if result["error"]:
            return {"success": False, "error": result["error"]}
        path_length = int(result["path_length"]) if result["found_solution"] else 0

        score = round(0.5 * path_length + branch_points + dead_ends, 2)
        if score < 30:
            difficulty = "Easy"
        elif score < 80:
            difficulty = "Medium"
        elif score < 150:
            difficulty = "Hard"
        else:
            difficulty = "Expert"

        return {
            "success": True,
            "error": None,
            "complexity_score": float(score),
            "path_length": path_length,
            "branch_points": branch_points,
            "dead_ends": dead_ends,
            "difficulty_level": difficulty,
            "open_cells": int(open_grid.sum()),
            "shape": [int(matrix.shape[0]), int(matrix.shape[1])],
        }
