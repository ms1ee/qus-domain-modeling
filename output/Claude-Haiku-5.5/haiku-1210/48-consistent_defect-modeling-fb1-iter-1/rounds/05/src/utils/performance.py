"""Algorithm performance comparison and maze complexity evaluation."""

from __future__ import annotations

import statistics
import tracemalloc
from typing import Dict, List

import numpy as np

from algorithms.grid_utils import (
    PATH_VALUE,
    bfs_distances,
    farthest_point,
    normalize_point,
    open_neighbors,
    validate_maze_matrix,
)
from path_finder import PathFinder, normalize_algorithm

SPACE_COMPLEXITY: Dict[str, str] = {
    "dfs": "time O(V+E); space O(V) visited map + O(d) stack, d = search depth",
    "bfs": "time O(V+E); space O(V) parent map + queue",
    "astar": "time O(E log V); space O(V) open heap + g-score map",
}

# Thresholds apply to complexity_score (higher = more complex).
DIFFICULTY_THRESHOLDS = ((1.5, "Hard"), (0.5, "Medium"))


class PerformanceAnalyzer:
    """Compares pathfinding algorithms on the same maze."""

    def __init__(self) -> None:
        self.finder = PathFinder()
        self.iterations = 0
        self.algorithms: List[str] = []

    def compare_algorithms(
        self, maze_matrix, start_point, end_point, algorithms, iterations=5
    ) -> dict:
        report = {
            "success": False,
            "error": None,
            "algorithms": [],
            "iterations": 0,
            "time_statistics": {},
            "explored_nodes_comparison": {},
            "path_length_comparison": {},
            "space_complexity": {},
            "recommendations": [],
        }
        try:
            names = self._parse_algorithms(algorithms)
            runs = self._parse_iterations(iterations)
            maze = validate_maze_matrix(maze_matrix)
            start = normalize_point(start_point, "start_point")
            end = normalize_point(end_point, "end_point")
            self.iterations = runs
            self.algorithms = names
            report["algorithms"] = list(names)
            report["iterations"] = runs

            for name in names:
                timings: List[float] = []
                explored: List[int] = []
                lengths: List[int] = []
                last: dict = {}
                for _ in range(runs):
                    last = self.finder.solve(name, maze, start, end)
                    if last["error"] is not None:
                        raise ValueError(f"{name}: {last['error']}")
                    timings.append(float(last["search_time"]))
                    explored.append(int(last["explored_nodes_count"]))
                    lengths.append(int(last["path_length"]))
                report["time_statistics"][name] = self._time_stats(timings)
                report["explored_nodes_comparison"][name] = {
                    "mean": float(statistics.mean(explored)),
                    "min": min(explored),
                    "max": max(explored),
                    "last": explored[-1],
                }
                report["path_length_comparison"][name] = {
                    "path_length": last["path_length"],
                    "mean_path_length": float(statistics.mean(lengths)),
                    "found_solution": bool(last["found_solution"]),
                }
                report["space_complexity"][name] = {
                    "peak_memory_bytes": self._peak_memory(name, maze, start, end),
                    "complexity": SPACE_COMPLEXITY.get(name, "unknown"),
                }

            report["recommendations"] = self._recommend(report)
            report["success"] = True
        except (TypeError, ValueError) as exc:
            report["error"] = str(exc)
        return report

    @staticmethod
    def _parse_algorithms(algorithms) -> List[str]:
        if not isinstance(algorithms, (list, tuple)) or not algorithms:
            raise ValueError("algorithms must be a non-empty list of algorithm names")
        names: List[str] = []
        for alg in algorithms:
            name = normalize_algorithm(alg)
            if name not in names:
                names.append(name)
        return names

    @staticmethod
    def _parse_iterations(iterations) -> int:
        if isinstance(iterations, bool) or not isinstance(iterations, (int, np.integer)):
            raise TypeError("iterations must be an integer")
        if iterations <= 0:
            raise ValueError("iterations must be a positive integer")
        return int(iterations)

    @staticmethod
    def _time_stats(timings: List[float]) -> dict:
        return {
            "mean": float(statistics.mean(timings)),
            "median": float(statistics.median(timings)),
            "min": float(min(timings)),
            "max": float(max(timings)),
            "stdev": float(statistics.pstdev(timings)) if len(timings) > 1 else 0.0,
            "unit": "seconds",
        }

    def _peak_memory(self, name, maze, start, end) -> int:
        was_tracing = tracemalloc.is_tracing()
        if not was_tracing:
            tracemalloc.start()
        else:
            tracemalloc.reset_peak()
        try:
            self.finder.solve(name, maze, start, end)
            _, peak = tracemalloc.get_traced_memory()
        finally:
            if not was_tracing:
                tracemalloc.stop()
        return int(peak)

    @staticmethod
    def _recommend(report: dict) -> List[str]:
        names = report["algorithms"]
        times = {n: report["time_statistics"][n]["mean"] for n in names}
        explored = {n: report["explored_nodes_comparison"][n]["mean"] for n in names}
        lengths = {n: report["path_length_comparison"][n]["path_length"] for n in names}
        found = {n: report["path_length_comparison"][n]["found_solution"] for n in names}
        memory = {n: report["space_complexity"][n]["peak_memory_bytes"] for n in names}

        recs: List[str] = []
        found_names = [n for n in names if found[n]]
        if not found_names:
            recs.append(
                "No algorithm found a path between the given start and end points; "
                "check that both lie in the same connected region."
            )
            return recs

        fastest = min(found_names, key=lambda n: times[n])
        recs.append(
            f"Fastest on this maze: {fastest} "
            f"(mean {times[fastest] * 1000:.3f} ms over {report['iterations']} run(s))."
        )

        if "bfs" in found_names:
            recs.append(
                f"BFS guarantees the shortest path ({lengths['bfs']} steps); "
                "use it when optimality matters in multi-path mazes."
            )

        if "dfs" in found_names and "bfs" in found_names:
            extra = lengths["dfs"] - lengths["bfs"]
            if extra > 0:
                recs.append(
                    f"DFS returned a path {extra} step(s) longer than the shortest path "
                    f"({lengths['dfs']} vs {lengths['bfs']}); DFS suits single-path scenarios "
                    "where optimality is not required."
                )
            else:
                recs.append(
                    "DFS matched the shortest path on this maze, but DFS does not guarantee "
                    "optimality; prefer BFS or A* when the shortest route matters."
                )

        if "astar" in found_names and "bfs" in found_names:
            if lengths["astar"] != lengths["bfs"]:
                recs.append("Warning: A* and BFS path lengths differ; check the maze data.")
            ratio = explored["astar"] / explored["bfs"] if explored["bfs"] > 0 else 1.0
            if ratio <= 0.8:
                recs.append(
                    f"A* explored {ratio * 100:.0f}% of the nodes BFS explored while finding "
                    "an optimal path of the same length; A* suits larger or complex mazes."
                )
            else:
                recs.append(
                    f"A* explored {ratio * 100:.0f}% of the nodes BFS explored on this maze; "
                    "for small, simple mazes BFS is an adequate and simpler choice."
                )

        lowest = min(names, key=lambda n: memory[n])
        recs.append(
            f"Lowest peak memory: {lowest} ({memory[lowest]} bytes); "
            "choose it when memory is the main constraint."
        )
        return recs


class ComplexityEvaluator:
    """Scores maze complexity from route length and maze size.

    complexity_score = 1000 * path_length / (open_cells * max(rows, cols)), where
    path_length is the BFS distance from the first open cell to the farthest
    reachable open cell. The score falls steeply as the maze grows, so smaller
    mazes with a comparable route score higher. Branch points and dead ends are
    reported separately and do not enter the score.
    """

    def __init__(self, maze_matrix) -> None:
        self.maze_matrix = maze_matrix

    def evaluate(self) -> dict:
        result = {
            "success": False,
            "error": None,
            "complexity_score": 0.0,
            "path_length": 0,
            "branch_points": 0,
            "dead_ends": 0,
            "open_cells": 0,
            "difficulty_level": "Unknown",
            "start_point": None,
            "end_point": None,
        }
        try:
            maze = validate_maze_matrix(self.maze_matrix)
            open_mask = maze == PATH_VALUE
            open_cells = int(np.count_nonzero(open_mask))
            if open_cells == 0:
                raise ValueError("maze has no open path cells")

            first = np.argwhere(open_mask)[0]
            start = (int(first[0]), int(first[1]))
            end = farthest_point(maze, start)
            path_length = bfs_distances(maze, start)[end]

            branch_points = 0
            dead_ends = 0
            for row, col in np.argwhere(open_mask):
                degree = len(open_neighbors(maze, (int(row), int(col))))
                if degree >= 3:
                    branch_points += 1
                elif degree == 1:
                    dead_ends += 1

            largest_side = max(maze.shape)
            score = round(1000.0 * path_length / (open_cells * largest_side), 3)
            difficulty = "Easy"
            for threshold, label in DIFFICULTY_THRESHOLDS:
                if score >= threshold:
                    difficulty = label
                    break

            result.update(
                success=True,
                complexity_score=float(score),
                path_length=int(path_length),
                branch_points=branch_points,
                dead_ends=dead_ends,
                open_cells=open_cells,
                difficulty_level=difficulty,
                start_point=[start[0], start[1]],
                end_point=[end[0], end[1]],
            )
        except (TypeError, ValueError) as exc:
            result["error"] = str(exc)
        return result
