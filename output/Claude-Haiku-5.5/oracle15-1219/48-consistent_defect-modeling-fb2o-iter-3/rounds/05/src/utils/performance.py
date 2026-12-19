"""Algorithm performance comparison and maze complexity evaluation."""

from __future__ import annotations

import numbers
import statistics
import tracemalloc

import numpy as np

from algorithms.common import (
    PATH_VALUE,
    bfs_distances,
    ensure_maze,
    iter_neighbors,
    parse_point,
)
from config import DEFAULT_ITERATIONS, SUPPORTED_SOLVERS
from path_finder import PathFinder

SPACE_COMPLEXITY = {
    "dfs": "O(V) for the stack and visited map",
    "bfs": "O(V) for the queue and parent map",
    "astar": "O(V) for the open heap and g-score map",
}

ALGORITHM_GUIDANCE = {
    "dfs": "DFS: low memory and suitable for single-path scenarios; it does not guarantee the shortest path.",
    "bfs": "BFS: guarantees the shortest path, suitable for multi-path mazes.",
    "astar": "A*: guarantees an optimal path with heuristic guidance, suitable for large or complex mazes.",
}


class PerformanceAnalyzer:
    """Compare pathfinding algorithms on one maze."""

    def __init__(self):
        self.iterations = 0
        self.algorithms = []

    def compare_algorithms(self, maze_matrix, start_point, end_point, algorithms=None, iterations=DEFAULT_ITERATIONS):
        """Benchmark the given algorithms and build a comparison report.

        Returns a dict with keys: success, error, time_statistics,
        explored_nodes, path_lengths, found_solution, space_complexity,
        recommendations.
        """
        try:
            maze = ensure_maze(maze_matrix)
            start = parse_point(start_point, maze.shape, "start_point")
            end = parse_point(end_point, maze.shape, "end_point")
            algs = self._normalize_algorithms(algorithms)
            iters = self._normalize_iterations(iterations)
        except ValueError as exc:
            return self._error_report(str(exc))

        self.iterations = iters
        self.algorithms = list(algs)
        finder = PathFinder()
        time_stats, explored, lengths, found, space = {}, {}, {}, {}, {}

        for alg in algs:
            durations = []
            last = None
            for _ in range(iters):
                res = finder.solve(alg, maze, start, end)
                if not res["success"]:
                    return self._error_report(res["error"])
                durations.append(res["search_time"])
                last = res

            was_tracing = tracemalloc.is_tracing()
            if not was_tracing:
                tracemalloc.start()
            try:
                tracemalloc.clear_traces()
                finder.solve(alg, maze, start, end)
                _, peak = tracemalloc.get_traced_memory()
            finally:
                if not was_tracing:
                    tracemalloc.stop()

            time_stats[alg] = {
                "mean": statistics.fmean(durations),
                "min": min(durations),
                "max": max(durations),
                "stdev": statistics.stdev(durations) if len(durations) > 1 else 0.0,
                "iterations": iters,
            }
            explored[alg] = last["explored_nodes_count"]
            lengths[alg] = last["path_length"]
            found[alg] = last["found_solution"]
            space[alg] = {
                "theoretical": SPACE_COMPLEXITY[alg],
                "peak_kb": round(peak / 1024.0, 3),
            }

        recommendations = self._recommend(algs, time_stats, explored, lengths, found, space)
        return {
            "success": True,
            "error": None,
            "time_statistics": time_stats,
            "explored_nodes": explored,
            "path_lengths": lengths,
            "found_solution": found,
            "space_complexity": space,
            "recommendations": recommendations,
        }

    @staticmethod
    def _recommend(algs, time_stats, explored, lengths, found, space):
        recs = [ALGORITHM_GUIDANCE[a] for a in algs]
        found_algs = [a for a in algs if found[a]]
        if not found_algs:
            recs.append("No algorithm found a path; check the maze connectivity and endpoints.")
            return recs

        best_len = min(lengths[a] for a in found_algs)
        optimal = [a for a in found_algs if lengths[a] == best_len]
        recs.append(
            f"Shortest path length is {best_len}, achieved by: {', '.join(optimal)}."
        )
        if "bfs" in optimal or "astar" in optimal:
            recs.append(
                "BFS and A* guarantee the shortest path; prefer them when optimality matters."
            )
        if "dfs" in found_algs and lengths["dfs"] > best_len:
            recs.append(
                f"DFS path is longer ({lengths['dfs']} vs {best_len}); use DFS only when any "
                "valid path is acceptable or memory is tight."
            )
        if "bfs" in found_algs and "astar" in found_algs and explored["bfs"] > 0:
            ratio = explored["astar"] / explored["bfs"]
            if ratio < 0.8:
                recs.append(
                    f"A* explored {ratio:.0%} of the nodes BFS explored; prefer A* for large "
                    "or complex mazes."
                )
            else:
                recs.append(
                    f"A* explored {ratio:.0%} of the nodes BFS explored on this maze; the "
                    "heuristic prunes little here, so BFS is equally suitable for small mazes."
                )
        fastest = min(found_algs, key=lambda a: time_stats[a]["mean"])
        recs.append(
            f"Fastest mean search time: {fastest} ({time_stats[fastest]['mean']:.6f}s)."
        )
        fewest = min(found_algs, key=lambda a: explored[a])
        recs.append(f"Fewest nodes explored: {fewest} ({explored[fewest]} nodes).")
        lowest_mem = min(algs, key=lambda a: space[a]["peak_kb"])
        recs.append(
            f"Lowest peak memory: {lowest_mem} ({space[lowest_mem]['peak_kb']} KB)."
        )
        return recs

    @staticmethod
    def _normalize_algorithms(algorithms):
        if algorithms is None:
            return list(SUPPORTED_SOLVERS)
        if isinstance(algorithms, str):
            algorithms = [algorithms]
        if not isinstance(algorithms, (list, tuple)):
            raise ValueError("algorithms must be a list of algorithm names")
        if not algorithms:
            raise ValueError("algorithms list must not be empty")
        result = []
        for name in algorithms:
            if not isinstance(name, str) or name.strip().lower() not in SUPPORTED_SOLVERS:
                raise ValueError(
                    f"unsupported algorithm {name!r}; choose from {SUPPORTED_SOLVERS}"
                )
            key = name.strip().lower()
            if key not in result:
                result.append(key)
        return result

    @staticmethod
    def _normalize_iterations(iterations):
        if isinstance(iterations, (bool, np.bool_)) or not isinstance(iterations, numbers.Integral):
            raise ValueError("iterations must be an integer")
        if iterations < 1:
            raise ValueError(f"iterations must be at least 1, got {iterations}")
        return int(iterations)

    @staticmethod
    def _error_report(message):
        return {
            "success": False,
            "error": message,
            "time_statistics": {},
            "explored_nodes": {},
            "path_lengths": {},
            "found_solution": {},
            "space_complexity": {},
            "recommendations": [],
        }


class ComplexityEvaluator:
    """Assess how complex a maze is to solve.

    Score = 100 * (0.6 * path_length / region_size + 0.4 * decisions / region_size),
    where decisions are branch points (3+ open neighbours) plus dead ends
    (exactly one open neighbour) in the region reachable from the start.
    """

    def __init__(self, maze_matrix=None):
        self.maze_matrix = maze_matrix

    def evaluate(self, maze_matrix=None, start_point=None, end_point=None):
        matrix = maze_matrix if maze_matrix is not None else self.maze_matrix
        try:
            maze = ensure_maze(matrix)
            open_cells = np.argwhere(maze == PATH_VALUE)
            if open_cells.size == 0:
                raise ValueError("maze has no passable cells")
            if start_point is None:
                start = (int(open_cells[0][0]), int(open_cells[0][1]))
            else:
                start = parse_point(start_point, maze.shape, "start_point")
            dist, order = bfs_distances(maze, start)
            if end_point is None:
                end = order[-1]
            else:
                end = parse_point(end_point, maze.shape, "end_point")
                if end not in dist:
                    raise ValueError("end_point is not reachable from start_point")
            path_length = dist[end] + 1

            branch_points = 0
            dead_ends = 0
            for cell in order:
                degree = sum(1 for _ in iter_neighbors(maze, cell))
                if degree >= 3:
                    branch_points += 1
                elif degree == 1:
                    dead_ends += 1

            region = len(order)
            score = 100.0 * (
                0.6 * path_length / region + 0.4 * (branch_points + dead_ends) / region
            )
            return {
                "success": True,
                "error": None,
                "complexity_score": round(score, 2),
                "path_length": int(path_length),
                "branch_points": int(branch_points),
                "dead_ends": int(dead_ends),
                "difficulty_level": self._difficulty(score),
                "start_point": [start[0], start[1]],
                "end_point": [end[0], end[1]],
            }
        except ValueError as exc:
            return {
                "success": False,
                "error": str(exc),
                "complexity_score": 0.0,
                "path_length": 0,
                "branch_points": 0,
                "dead_ends": 0,
                "difficulty_level": "unknown",
                "start_point": None,
                "end_point": None,
            }

    @staticmethod
    def _difficulty(score):
        if score < 15:
            return "easy"
        if score < 30:
            return "medium"
        if score < 45:
            return "hard"
        return "expert"
