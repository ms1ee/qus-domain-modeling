"""Performance analysis: algorithm comparison and maze complexity evaluation."""

import math

import numpy as np

from algorithms._common import ensure_maze_array, parse_point
from config import (
    DEFAULT_ITERATIONS,
    SOLVER_ALGORITHMS,
    difficulty_level,
    normalize_solver_name,
)
from path_finder import PathFinder

SPACE_COMPLEXITY = {
    "dfs": "O(V) worst case; stack holds only the current path, low memory usage",
    "bfs": "O(V) queue and parent map; the frontier can grow large in open mazes",
    "astar": "O(V) closed/parent maps plus O(V log V) priority queue overhead",
}


def _stats(values):
    arr = np.asarray(values, dtype=float)
    return {
        "mean": float(np.mean(arr)),
        "min": float(np.min(arr)),
        "max": float(np.max(arr)),
        "std": float(np.std(arr)),
    }


def _failure(message):
    return {"success": False, "error": message}


class PerformanceAnalyzer:
    """Compares solver performance and evaluates maze complexity."""

    def __init__(self):
        self._finder = PathFinder()

    def compare_algorithms(self, maze_matrix, start_point, end_point,
                           algorithms=None, iterations=DEFAULT_ITERATIONS):
        """Run each algorithm several times and build a comparison report.

        Args:
            maze_matrix: uint8 maze matrix.
            start_point: [row, col] start.
            end_point: [row, col] end.
            algorithms: list of solver names (default: dfs, bfs, astar).
            iterations: number of timed repetitions per algorithm (>= 1).

        Returns:
            dict with success, error, time_statistics, explored_nodes,
            path_length, space_complexity, fastest_algorithm, recommendations
            (list[str]) and report (str).
        """
        if algorithms is None:
            algorithms = list(SOLVER_ALGORITHMS)
        if isinstance(algorithms, str):
            algorithms = [algorithms]
        if isinstance(iterations, bool) or not isinstance(iterations, (int, np.integer)) or iterations < 1:
            return _failure("iterations must be a positive integer")
        try:
            requested = list(algorithms)
        except TypeError:
            return _failure("algorithms must be a list of solver names")
        if not requested:
            return _failure("no algorithms specified")

        names = []
        for alg in requested:
            key = normalize_solver_name(alg)
            if key is None:
                return _failure(f"unsupported algorithm {alg!r}; choose from {', '.join(SOLVER_ALGORITHMS)}")
            if key not in names:
                names.append(key)

        try:
            arr = ensure_maze_array(maze_matrix)
            start = parse_point(start_point, arr.shape, "start_point")
            end = parse_point(end_point, arr.shape, "end_point")
        except ValueError as exc:
            return _failure(str(exc))

        time_stats, explored_stats, path_len, space = {}, {}, {}, {}
        for name in names:
            times, explored_counts, lengths = [], [], []
            for _ in range(int(iterations)):
                res = self._finder.solve(name, arr, start, end)
                if not res["found_solution"]:
                    return _failure(f"{name} failed: {res.get('error') or 'no path found'}")
                times.append(res["search_time"])
                explored_counts.append(res["explored_nodes_count"])
                lengths.append(res["path_length"])
            time_stats[name] = _stats(times)
            explored_stats[name] = _stats(explored_counts)
            path_len[name] = int(lengths[0])
            space[name] = SPACE_COMPLEXITY[name]

        fastest = min(names, key=lambda n: time_stats[n]["mean"])
        recommendations = self._recommendations(names, time_stats, explored_stats, path_len, fastest)
        report = self._format_report(names, int(iterations), time_stats, explored_stats, path_len, recommendations)

        return {
            "success": True,
            "error": None,
            "algorithms": names,
            "iterations": int(iterations),
            "time_statistics": time_stats,
            "explored_nodes": explored_stats,
            "path_length": path_len,
            "space_complexity": space,
            "fastest_algorithm": fastest,
            "recommendations": recommendations,
            "report": report,
        }

    @staticmethod
    def _recommendations(names, time_stats, explored_stats, path_len, fastest):
        recs = []
        shortest = min(path_len.values())
        if "bfs" in names:
            recs.append(
                f"BFS guarantees the shortest path (length {path_len['bfs']}); "
                "use it when path optimality matters, especially in multi-path mazes."
            )
        if "astar" in names:
            if "bfs" in names and path_len["astar"] == path_len["bfs"]:
                recs.append(f"A* also returned an optimal path of the same length ({path_len['astar']}).")
            if "bfs" in names and explored_stats["bfs"]["mean"] > 0:
                ratio = explored_stats["astar"]["mean"] / explored_stats["bfs"]["mean"]
                recs.append(
                    f"A* explored {ratio * 100:.1f}% of the nodes BFS explored; "
                    "prefer A* for large or complex mazes where search efficiency matters."
                )
            else:
                recs.append("A* finds an optimal path with a heuristic; prefer it for complex mazes.")
        if "dfs" in names:
            if path_len["dfs"] > shortest:
                overhead = (path_len["dfs"] / shortest - 1) * 100
                recs.append(
                    f"DFS path is {overhead:.1f}% longer than the shortest path; DFS suits quick "
                    "single-path searches and uses little memory."
                )
            else:
                recs.append(
                    "DFS happened to find a shortest path on this maze, but this is not guaranteed "
                    "in general; use BFS or A* when optimality is required."
                )
        recs.append(
            f"Fastest measured search: {fastest} (mean {time_stats[fastest]['mean']:.6f} s)."
        )
        return recs

    @staticmethod
    def _format_report(names, iterations, time_stats, explored_stats, path_len, recommendations):
        lines = [f"Algorithm performance comparison ({iterations} iteration(s))", ""]
        lines.append(f"{'algorithm':<10}{'mean time (s)':>16}{'min (s)':>14}{'max (s)':>14}"
                     f"{'std (s)':>14}{'explored':>12}{'path len':>10}")
        for name in names:
            t = time_stats[name]
            lines.append(
                f"{name:<10}{t['mean']:>16.6f}{t['min']:>14.6f}{t['max']:>14.6f}{t['std']:>14.6f}"
                f"{explored_stats[name]['mean']:>12.1f}{path_len[name]:>10d}"
            )
        lines.append("")
        lines.append("Recommendations:")
        lines.extend(f"- {rec}" for rec in recommendations)
        return "\n".join(lines)

    def evaluate_complexity(self, maze_matrix):
        """Evaluate maze complexity.

        The path length is measured by BFS from the first open cell (row-major)
        to the last open cell. The score grows with the number of open cells
        (size), branch points and dead ends, and the path length.

        Returns:
            dict with success, error, complexity_score (0-100), difficulty_level,
            path_length, branch_points, dead_ends and statistics (dict with the
            same values plus open_cells and shape).
        """
        try:
            arr = ensure_maze_array(maze_matrix)
        except ValueError as exc:
            return _failure(str(exc))

        passable = arr == 0
        open_cells = int(np.count_nonzero(passable))
        if open_cells == 0:
            return _failure("maze has no open cells")

        coords = np.argwhere(passable)
        start = (int(coords[0][0]), int(coords[0][1]))
        end = (int(coords[-1][0]), int(coords[-1][1]))

        padded = np.pad(passable.astype(np.int32), 1, mode="constant")
        neighbour_counts = (padded[:-2, 1:-1] + padded[2:, 1:-1]
                            + padded[1:-1, :-2] + padded[1:-1, 2:])
        branch_points = int(np.count_nonzero(passable & (neighbour_counts >= 3)))
        dead_ends = int(np.count_nonzero(passable & (neighbour_counts == 1)))

        search = self._finder.solve("bfs", arr, start, end)
        path_length = int(search["path_length"]) if search["found_solution"] else 0

        score = (
            8.0 * math.log2(open_cells + 1)
            + 20.0 * (branch_points / open_cells)
            + 10.0 * (dead_ends / open_cells)
            + 20.0 * (path_length / open_cells)
        )
        score = round(min(100.0, score), 2)
        level = difficulty_level(score)

        statistics = {
            "path_length": path_length,
            "branch_points": branch_points,
            "dead_ends": dead_ends,
            "open_cells": open_cells,
            "shape": list(arr.shape),
        }
        return {
            "success": True,
            "error": None,
            "complexity_score": score,
            "difficulty_level": level,
            "path_length": path_length,
            "branch_points": branch_points,
            "dead_ends": dead_ends,
            "statistics": statistics,
        }
