"""Algorithm comparison and maze complexity evaluation."""

import time

import numpy as np

from algorithms.astar_solver import solve_astar
from algorithms.bfs_solver import solve_bfs
from algorithms.common import as_maze_array, bfs_distances
from algorithms.dfs_solver import solve_dfs
from config import (
    COMPLEXITY_WEIGHTS,
    DEFAULT_DIFFICULTY,
    DEFAULT_ITERATIONS,
    DIFFICULTY_LEVELS,
    PATH,
    SOLVING_ALGORITHMS,
)

SOLVERS = {"dfs": solve_dfs, "bfs": solve_bfs, "astar": solve_astar}


class PerformanceAnalyzer:
    """Compare pathfinding algorithms and evaluate maze complexity."""

    def compare_algorithms(self, maze_matrix, start_point, end_point, algorithms=None,
                           iterations=DEFAULT_ITERATIONS):
        """Run the given algorithms repeatedly and build a comparison report.

        Args:
            maze_matrix: maze as a 2-D 0/1 array.
            start_point: [row, col] start coordinates.
            end_point: [row, col] end coordinates.
            algorithms: list of "dfs", "bfs", "astar" (default: all three).
            iterations: number of timed runs per algorithm (>= 1).

        Returns:
            dict with keys error, iterations, results (per algorithm statistics),
            comparison (best algorithm per criterion) and recommendations
            (list of str). On invalid input, ``error`` is set and
            ``recommendations`` explains why the comparison was aborted.
        """
        try:
            names = self._normalize_algorithms(algorithms)
            iterations = self._normalize_iterations(iterations)
            as_maze_array(maze_matrix)
        except (TypeError, ValueError) as exc:
            return self._error_report(str(exc))

        results = {}
        for name in names:
            runs = []
            for _ in range(iterations):
                res = SOLVERS[name](maze_matrix, start_point, end_point)
                if res["error"]:
                    return self._error_report(res["error"])
                runs.append(res)
            results[name] = self._summarize(runs)

        return {
            "error": None,
            "iterations": iterations,
            "results": results,
            "comparison": self._compare(results),
            "recommendations": self._recommend(results),
        }

    def evaluate_complexity(self, maze_matrix):
        """Assess the complexity of a maze.

        The start is the first open cell in row-major order and the end is the
        open cell farthest from it. The complexity score (0-100) combines the
        normalised path length, branch point density and dead end density.

        Returns:
            dict with keys error, complexity_score, difficulty, start_point,
            end_point and statistics (path_length, branch_points, dead_ends,
            open_cells, reachable_cells, is_connected).
        """
        try:
            maze = as_maze_array(maze_matrix)
        except (TypeError, ValueError) as exc:
            return self._complexity_error(str(exc))

        open_mask = maze == PATH
        open_count = int(np.count_nonzero(open_mask))
        if open_count == 0:
            return self._complexity_error("maze has no open cells")

        first = np.argwhere(open_mask)[0]
        start = (int(first[0]), int(first[1]))
        dist = bfs_distances(maze, start)
        reachable = int(np.count_nonzero(dist >= 0))
        far_idx = int(np.argmax(dist))
        fr, fc = np.unravel_index(far_idx, dist.shape)
        end = (int(fr), int(fc))
        path_length = int(dist.max())

        degree = self._open_degree(open_mask)
        branch_points = int(np.count_nonzero(open_mask & (degree >= 3)))
        dead_ends = int(np.count_nonzero(open_mask & (degree == 1)))

        path_ratio = path_length / open_count
        branch_ratio = branch_points / open_count
        dead_ratio = dead_ends / open_count
        w = COMPLEXITY_WEIGHTS
        score = 100.0 * (
            w["path"] * min(1.0, path_ratio * 2.0)
            + w["branch"] * min(1.0, branch_ratio * 5.0)
            + w["dead_end"] * min(1.0, dead_ratio * 10.0)
        )
        score = round(float(score), 2)

        return {
            "error": None,
            "complexity_score": score,
            "difficulty": self._difficulty(score),
            "start_point": [start[0], start[1]],
            "end_point": [end[0], end[1]],
            "statistics": {
                "path_length": path_length,
                "branch_points": branch_points,
                "dead_ends": dead_ends,
                "open_cells": open_count,
                "reachable_cells": reachable,
                "is_connected": reachable == open_count,
            },
        }

    # ----------------------------------------------------------------- helpers
    @staticmethod
    def _normalize_algorithms(algorithms):
        if algorithms is None:
            names = list(SOLVING_ALGORITHMS)
        elif isinstance(algorithms, str):
            names = [algorithms]
        else:
            try:
                names = list(algorithms)
            except TypeError as exc:
                raise TypeError("algorithms must be a list of algorithm names") from exc
        if not names:
            raise ValueError("algorithms must not be empty")
        normalized = []
        for item in names:
            if not isinstance(item, str):
                raise TypeError(f"algorithm names must be strings, got {item!r}")
            key = item.strip().lower()
            if key not in SOLVERS:
                raise ValueError(
                    f"unsupported algorithm '{item}'; choose from {list(SOLVERS)}"
                )
            if key not in normalized:
                normalized.append(key)
        return normalized

    @staticmethod
    def _normalize_iterations(iterations):
        if isinstance(iterations, bool) or not isinstance(iterations, (int, np.integer)):
            raise TypeError("iterations must be an integer")
        if iterations < 1:
            raise ValueError("iterations must be at least 1")
        return int(iterations)

    @staticmethod
    def _error_report(message):
        return {
            "error": message,
            "iterations": 0,
            "results": {},
            "comparison": {},
            "recommendations": [f"Comparison aborted: {message}"],
        }

    @staticmethod
    def _summarize(runs):
        times = [r["search_time"] for r in runs]
        explored = [r["explored_nodes_count"] for r in runs]
        last = runs[-1]
        return {
            "found_solution": bool(last["found_solution"]),
            "path_length": int(last["path_length"]),
            "avg_search_time": float(np.mean(times)),
            "min_search_time": float(np.min(times)),
            "max_search_time": float(np.max(times)),
            "avg_explored_nodes": float(np.mean(explored)),
            "iterations": len(runs),
        }

    @staticmethod
    def _compare(results):
        found = {n: r for n, r in results.items() if r["found_solution"]}
        if not found:
            return {"fastest": None, "fewest_explored_nodes": None, "shortest_path": None}
        return {
            "fastest": min(found, key=lambda n: found[n]["avg_search_time"]),
            "fewest_explored_nodes": min(found, key=lambda n: found[n]["avg_explored_nodes"]),
            "shortest_path": min(found, key=lambda n: found[n]["path_length"]),
        }

    @staticmethod
    def _recommend(results):
        recs = []
        found = {n: r for n, r in results.items() if r["found_solution"]}
        if not found:
            recs.append("No algorithm found a path; check that start and end are connected.")
            return recs

        best_len = min(r["path_length"] for r in found.values())
        optimal = [n for n in found if found[n]["path_length"] == best_len]
        recs.append(
            f"Shortest path length is {best_len} (found by: {', '.join(optimal)})."
        )
        if "dfs" in found and found["dfs"]["path_length"] > best_len:
            extra = (found["dfs"]["path_length"] - best_len) / best_len * 100.0
            recs.append(
                f"DFS path is {extra:.1f}% longer than optimal; use DFS only when any "
                "path suffices and memory is limited."
            )
        fastest = min(found, key=lambda n: found[n]["avg_search_time"])
        recs.append(
            f"Fastest on this maze: {fastest} "
            f"({found[fastest]['avg_search_time'] * 1000:.3f} ms average)."
        )
        if "astar" in found and "bfs" in found:
            bfs_exp = found["bfs"]["avg_explored_nodes"]
            astar_exp = found["astar"]["avg_explored_nodes"]
            if bfs_exp > 0:
                reduction = (bfs_exp - astar_exp) / bfs_exp * 100.0
                if reduction > 0:
                    recs.append(
                        f"A* explored {reduction:.1f}% fewer nodes than BFS; prefer A* "
                        "for large or complex mazes."
                    )
                else:
                    recs.append(
                        f"A* explored {-reduction:.1f}% more nodes than BFS on this maze; "
                        "BFS is competitive for small mazes."
                    )
        if "bfs" in found or "astar" in found:
            recs.append("For guaranteed shortest paths use A* (preferred) or BFS.")
        return recs

    @staticmethod
    def _open_degree(open_mask):
        padded = np.pad(open_mask.astype(np.int32), 1, mode="constant")
        return (
            padded[:-2, 1:-1]
            + padded[2:, 1:-1]
            + padded[1:-1, :-2]
            + padded[1:-1, 2:]
        )

    @staticmethod
    def _difficulty(score):
        for upper, label in DIFFICULTY_LEVELS:
            if score < upper:
                return label
        return DEFAULT_DIFFICULTY

    @staticmethod
    def _complexity_error(message):
        return {
            "error": message,
            "complexity_score": None,
            "difficulty": None,
            "start_point": None,
            "end_point": None,
            "statistics": {},
        }
