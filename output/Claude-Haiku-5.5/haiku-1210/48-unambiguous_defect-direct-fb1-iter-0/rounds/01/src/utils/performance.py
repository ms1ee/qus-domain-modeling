"""Performance analysis: algorithm comparison and maze complexity evaluation."""

import math

import numpy as np

from algorithms.search_utils import bfs_order, open_neighbors, prepare_search_inputs
from config import (
    COMPLEXITY_DIFFICULTY_LEVELS,
    COMPLEXITY_SIZE_REFERENCE,
    COMPLEXITY_TOP_LEVEL,
    DEFAULT_ALGORITHMS,
    DEFAULT_ITERATIONS,
    MAX_ITERATIONS,
    PATH_VALUE,
    SUPPORTED_SOLVERS,
)
from maze_validator import normalize_matrix
from path_finder import PathFinder


def _summarize(values):
    arr = np.asarray(values, dtype=float)
    return {
        "mean": float(arr.mean()),
        "min": float(arr.min()),
        "max": float(arr.max()),
        "std": float(arr.std()),
    }


def _normalize_algorithms(algorithms):
    if algorithms is None:
        algorithms = list(DEFAULT_ALGORITHMS)
    elif isinstance(algorithms, str):
        algorithms = [algorithms]
    elif not isinstance(algorithms, (list, tuple)):
        return None, "algorithms must be a list of algorithm names"
    if len(algorithms) == 0:
        return None, "at least one algorithm must be specified"
    names = []
    for algo in algorithms:
        if not isinstance(algo, str) or algo.lower().strip() not in SUPPORTED_SOLVERS:
            return None, f"unsupported algorithm {algo!r}; choose from {list(SUPPORTED_SOLVERS)}"
        name = algo.lower().strip()
        if name not in names:
            names.append(name)
    return names, None


def _failure(message):
    return {
        "success": False,
        "error": message,
        "iterations": 0,
        "algorithms": [],
        "time_performance": {},
        "explored_node_comparison": {},
        "path_length_comparison": {},
        "results": {},
        "comparison": {},
        "recommendations": [],
    }


class PerformanceAnalyzer:
    """Compares pathfinding algorithms and evaluates maze complexity."""

    def __init__(self, path_finder=None):
        """Create an analyzer; ``path_finder`` may be injected for testing."""
        self._finder = path_finder if path_finder is not None else PathFinder()

    def compare_algorithms(self, maze_matrix, start_point, end_point,
                           algorithms=None, iterations=DEFAULT_ITERATIONS):
        """Run each algorithm several times and build a comparison report.

        Args:
            maze_matrix: 2-D maze (0 = path, 1 = wall).
            start_point: [row, col] start.
            end_point: [row, col] end.
            algorithms: list of "dfs", "bfs", "astar" (default: all three).
            iterations: number of timed repetitions per algorithm (1..1000).

        Returns:
            dict with success, error, iterations, algorithms, time_performance
            (per-algorithm mean/min/max/std in seconds), explored_node_comparison,
            path_length_comparison, results, comparison (fastest, fewest explored,
            shortest path, explored ratio) and recommendations (list[str]).
        """
        names, err = _normalize_algorithms(algorithms)
        if err:
            return _failure(err)
        if isinstance(iterations, (bool, np.bool_)) or not isinstance(iterations, (int, np.integer)):
            return _failure("iterations must be an integer")
        iterations = int(iterations)
        if not 1 <= iterations <= MAX_ITERATIONS:
            return _failure(f"iterations must be between 1 and {MAX_ITERATIONS}")

        arr, err = normalize_matrix(maze_matrix)
        if err:
            return _failure(err)
        info, err = prepare_search_inputs(arr, start_point, end_point)
        if err:
            return _failure(err)

        times = {a: [] for a in names}
        last = {}
        for _ in range(iterations):
            for algo in names:
                res = self._finder.solve(algo, arr, start_point, end_point)
                times[algo].append(float(res["search_time"]))
                last[algo] = res

        time_performance = {a: _summarize(times[a]) for a in names}
        explored = {a: int(last[a]["explored_nodes_count"]) for a in names}
        lengths = {a: int(last[a]["path_length"]) for a in names}
        found = {a: bool(last[a]["found_solution"]) for a in names}
        results = {
            a: {
                "found_solution": found[a],
                "path_length": lengths[a],
                "explored_nodes_count": explored[a],
                "mean_search_time": time_performance[a]["mean"],
                "error": last[a]["error"],
            }
            for a in names
        }

        found_algos = [a for a in names if found[a]]
        comparison = {
            "fastest": None,
            "fewest_explored_nodes": None,
            "shortest_path": None,
            "optimal_path_length": None,
            "optimal_algorithms": [],
            "astar_to_bfs_explored_ratio": None,
        }
        if found_algos:
            fastest = min(found_algos, key=lambda a: time_performance[a]["mean"])
            fewest = min(found_algos, key=lambda a: explored[a])
            optimal_len = min(lengths[a] for a in found_algos)
            optimal_algos = [a for a in found_algos if lengths[a] == optimal_len]
            comparison.update({
                "fastest": fastest,
                "fewest_explored_nodes": fewest,
                "shortest_path": optimal_algos[0],
                "optimal_path_length": optimal_len,
                "optimal_algorithms": optimal_algos,
            })
            if "astar" in found and "bfs" in found and explored["bfs"] > 0:
                comparison["astar_to_bfs_explored_ratio"] = explored["astar"] / explored["bfs"]

        recommendations = self._build_recommendations(
            names, found, time_performance, explored, lengths
        )

        return {
            "success": True,
            "error": None,
            "iterations": iterations,
            "algorithms": names,
            "time_performance": time_performance,
            "explored_node_comparison": explored,
            "path_length_comparison": lengths,
            "results": results,
            "comparison": comparison,
            "recommendations": recommendations,
        }

    @staticmethod
    def _build_recommendations(names, found, time_performance, explored, lengths):
        recs = []
        found_algos = [a for a in names if found[a]]
        if not found_algos:
            recs.append(
                "No algorithm found a path between start and end; "
                "check maze connectivity or the endpoints."
            )
            return recs

        fastest = min(found_algos, key=lambda a: time_performance[a]["mean"])
        recs.append(
            f"Fastest on average: {fastest} "
            f"({time_performance[fastest]['mean']:.6f} s per search)."
        )
        fewest = min(found_algos, key=lambda a: explored[a])
        recs.append(f"Fewest explored nodes: {fewest} ({explored[fewest]} nodes).")

        optimal_len = min(lengths[a] for a in found_algos)
        optimal_algos = [a for a in found_algos if lengths[a] == optimal_len]
        recs.append(
            f"Shortest path length is {optimal_len} cells, found by: "
            f"{', '.join(optimal_algos)}."
        )
        non_optimal = [a for a in found_algos if lengths[a] > optimal_len]
        if non_optimal:
            recs.append(
                f"Non-optimal paths from: {', '.join(non_optimal)}. "
                "Use BFS or A* when the shortest path is required."
            )

        best = min(optimal_algos, key=lambda a: time_performance[a]["mean"])
        recs.append(
            f"Recommended algorithm: {best} "
            "(optimal path with the lowest average search time among optimal solvers)."
        )
        if "astar" in optimal_algos and "bfs" in optimal_algos and explored["bfs"] > 0:
            saved = 100.0 * (1.0 - explored["astar"] / explored["bfs"])
            recs.append(
                f"A* explored {saved:.1f}% fewer nodes than BFS; prefer A* for large or complex mazes."
            )
        if "dfs" in found_algos and "dfs" not in optimal_algos:
            recs.append(
                "DFS is memory-efficient and fast for a single path, but its path is not optimal."
            )
        return recs

    def evaluate_complexity(self, maze_matrix):
        """Evaluate the structural complexity of a maze.

        The complexity score (0-100) combines a size term (log-scaled count of
        open cells) and a structure term (dead ends and branch points per open
        cell). Larger mazes therefore score higher.

        Returns:
            dict with success, error, complexity_score, difficulty and statistics
            (rows, cols, open_cells, wall_cells, path_length, branch_points,
            dead_ends, is_connected, size_term, structure_term). path_length is
            the number of cells on the longest shortest path starting from the
            first open cell in row-major order.
        """
        arr, err = normalize_matrix(maze_matrix)
        if err:
            return {"success": False, "error": err, "complexity_score": None,
                    "difficulty": None, "statistics": None}

        rows, cols = arr.shape
        open_mask = arr == PATH_VALUE
        open_cells = int(open_mask.sum())
        if open_cells == 0:
            return {"success": False, "error": "maze contains no open path cells",
                    "complexity_score": None, "difficulty": None, "statistics": None}

        grid = open_mask.tolist()
        branch_points = 0
        dead_ends = 0
        for r in range(rows):
            for c in range(cols):
                if grid[r][c]:
                    degree = len(open_neighbors(grid, (r, c)))
                    if degree == 1:
                        dead_ends += 1
                    elif degree >= 3:
                        branch_points += 1

        first = next((r, c) for r in range(rows) for c in range(cols) if grid[r][c])
        dist, order = bfs_order(grid, first)
        far = order[-1]
        path_length = dist[far] + 1

        size_term = min(100.0, 100.0 * math.log(open_cells + 1) / math.log(COMPLEXITY_SIZE_REFERENCE))
        structure_term = min(100.0, 200.0 * (dead_ends + branch_points) / open_cells)
        score = 0.7 * size_term + 0.3 * structure_term
        score = round(min(100.0, max(0.0, score)), 2)

        difficulty = COMPLEXITY_TOP_LEVEL
        for bound, label in COMPLEXITY_DIFFICULTY_LEVELS:
            if score < bound:
                difficulty = label
                break

        return {
            "success": True,
            "error": None,
            "complexity_score": score,
            "difficulty": difficulty,
            "statistics": {
                "rows": rows,
                "cols": cols,
                "open_cells": open_cells,
                "wall_cells": int(rows * cols - open_cells),
                "path_length": path_length,
                "branch_points": branch_points,
                "dead_ends": dead_ends,
                "is_connected": len(order) == open_cells,
                "size_term": round(size_term, 2),
                "structure_term": round(structure_term, 2),
            },
        }
