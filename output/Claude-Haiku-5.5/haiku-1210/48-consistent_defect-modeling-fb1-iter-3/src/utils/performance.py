"""Performance analysis: algorithm comparison and maze complexity evaluation."""

from __future__ import annotations

import statistics
import tracemalloc
from typing import Dict, List, Optional

import numpy as np

from algorithms.common import (
    check_maze_array,
    farthest_node,
    grid_distances,
    open_neighbors,
    prepare_search,
    validate_maze_values,
)
from path_finder import PathFinder

ALGORITHM_ALIASES: Dict[str, str] = {
    "dfs": "dfs",
    "bfs": "bfs",
    "astar": "astar",
    "a*": "astar",
    "a_star": "astar",
    "a-star": "astar",
}

SPACE_COMPLEXITY: Dict[str, str] = {
    "dfs": "O(V) worst case; stack holds frontier nodes, typically O(depth)",
    "bfs": "O(V) for the queue and parent map",
    "astar": "O(V) for the open set and g-score map",
}


def _names(algorithms: List[str]) -> str:
    return ", ".join(name.upper() for name in algorithms)


def _difficulty(score: float) -> str:
    if score < 10:
        return "Easy"
    if score < 20:
        return "Medium"
    if score < 30:
        return "Hard"
    return "Expert"


class PerformanceAnalyzer:
    """Compare pathfinding algorithms and evaluate maze complexity."""

    def __init__(self, iterations: int = 3, path_finder: Optional[PathFinder] = None) -> None:
        if isinstance(iterations, bool) or not isinstance(iterations, int) or iterations < 1:
            raise ValueError("iterations must be a positive integer")
        self.iterations = iterations
        self.path_finder = path_finder or PathFinder()

    def compare_algorithms(
        self,
        maze_matrix,
        start_point,
        end_point,
        algorithms=None,
        iterations=None,
    ) -> dict:
        """Run the listed algorithms on the maze and build a comparison report.

        Returns a dict with time_statistics, explored_node_comparison,
        path_length_comparison, space_complexity, found_solution and recommendations.
        """
        runs = self.iterations if iterations is None else iterations
        if isinstance(runs, bool) or not isinstance(runs, int) or runs < 1:
            return self._error("iterations must be a positive integer")

        if algorithms is None:
            names = ["dfs", "bfs", "astar"]
        elif isinstance(algorithms, (list, tuple)):
            names = list(algorithms)
        else:
            return self._error("algorithms must be a list of algorithm names")

        normalized: List[str] = []
        for name in names:
            key = ALGORITHM_ALIASES.get(str(name).strip().lower())
            if key is None:
                return self._error(f"Unsupported algorithm {name!r}")
            if key not in normalized:
                normalized.append(key)
        if len(normalized) < 2:
            return self._error("At least two distinct algorithms are required for comparison")

        start, end, error = prepare_search(maze_matrix, start_point, end_point)
        if error is not None:
            return self._error(error)

        time_stats: Dict[str, dict] = {}
        explored: Dict[str, int] = {}
        lengths: Dict[str, int] = {}
        found: Dict[str, bool] = {}
        space: Dict[str, dict] = {}

        for key in normalized:
            durations: List[float] = []
            last: dict = {}
            for _ in range(runs):
                last = self.path_finder.solve(key, maze_matrix, start, end)
                durations.append(float(last["search_time"]))
            time_stats[key] = {
                "mean": sum(durations) / len(durations),
                "min": min(durations),
                "max": max(durations),
                "stdev": statistics.pstdev(durations),
                "runs": runs,
            }
            explored[key] = int(last["explored_nodes_count"])
            lengths[key] = int(last["path_length"])
            found[key] = bool(last["found_solution"])
            space[key] = {
                "peak_memory_bytes": self._peak_memory(key, maze_matrix, start, end),
                "theoretical": SPACE_COMPLEXITY[key],
            }

        recommendations = self._recommendations(normalized, time_stats, explored, lengths, found, space)
        return {
            "success": True,
            "error": None,
            "algorithms": normalized,
            "iterations": runs,
            "time_statistics": time_stats,
            "explored_node_comparison": explored,
            "path_length_comparison": lengths,
            "found_solution": found,
            "space_complexity": space,
            "recommendations": recommendations,
        }

    def evaluate_complexity(self, maze_matrix, start_point=None, end_point=None) -> dict:
        """Evaluate maze complexity.

        complexity_score = 100 * path_length / (rows * columns); branch points and
        dead ends are reported in the statistics but do not enter the score.
        """
        error = check_maze_array(maze_matrix) or validate_maze_values(maze_matrix)
        if error is not None:
            return self._complexity_error(error)

        open_count = int(np.count_nonzero(maze_matrix == 0))
        if open_count == 0:
            return self._complexity_error("maze contains no path cells")
        rows, cols = maze_matrix.shape

        if start_point is None and end_point is None:
            first = np.argwhere(maze_matrix == 0)[0]
            start = (int(first[0]), int(first[1]))
            dist = grid_distances(maze_matrix, start)
            end = farthest_node(dist)
        else:
            if start_point is None or end_point is None:
                return self._complexity_error("both start_point and end_point are required")
            start, end, err = prepare_search(maze_matrix, start_point, end_point)
            if err is not None:
                return self._complexity_error(err)
            dist = grid_distances(maze_matrix, start)
            if end not in dist:
                return self._complexity_error("end_point is not reachable from start_point")

        path_length = dist[end] + 1
        branch_points = 0
        dead_ends = 0
        for row, col in np.argwhere(maze_matrix == 0):
            degree = sum(1 for _ in open_neighbors(maze_matrix, (int(row), int(col))))
            if degree >= 3:
                branch_points += 1
            elif degree == 1:
                dead_ends += 1

        score = round(100.0 * path_length / (rows * cols), 2)
        return {
            "success": True,
            "error": None,
            "complexity_score": score,
            "path_length": int(path_length),
            "branch_points": branch_points,
            "dead_ends": dead_ends,
            "difficulty_level": _difficulty(score),
            "open_cells": open_count,
            "start_point": [start[0], start[1]],
            "end_point": [end[0], end[1]],
        }

    def _peak_memory(self, key: str, maze, start, end) -> int:
        was_tracing = tracemalloc.is_tracing()
        if not was_tracing:
            tracemalloc.start()
        try:
            tracemalloc.reset_peak()
            self.path_finder.solve(key, maze, start, end)
            _, peak = tracemalloc.get_traced_memory()
        finally:
            if not was_tracing:
                tracemalloc.stop()
        return int(peak)

    def _recommendations(self, algos, time_stats, explored, lengths, found, space) -> List[str]:
        recs: List[str] = []
        solved = [a for a in algos if found[a]]
        if not solved:
            return [
                "No compared algorithm found a path; check that start and end are open "
                "cells in the same connected region."
            ]

        shortest = min(lengths[a] for a in solved)
        optimal = [a for a in solved if lengths[a] == shortest]
        recs.append(
            f"Shortest path has {shortest} cells; algorithm(s) returning it: {_names(optimal)}. "
            "Use BFS or A* when the shortest path is required."
        )

        if "dfs" in solved and "dfs" not in optimal:
            recs.append(
                f"DFS returned a path of {lengths['dfs']} cells, {lengths['dfs'] - shortest} longer "
                "than optimal; DFS suits single-path searches where path quality is secondary "
                "and memory is limited."
            )

        if "bfs" in optimal and "astar" in optimal:
            b_explored, a_explored = explored["bfs"], explored["astar"]
            if b_explored > 0 and a_explored < b_explored:
                saving = (1 - a_explored / b_explored) * 100
                recs.append(
                    f"A* explored {a_explored} nodes versus {b_explored} for BFS ({saving:.1f}% fewer) "
                    "while finding an optimal path of equal length; prefer A* for large or complex mazes."
                )
            else:
                recs.append(
                    f"A* explored {a_explored} nodes versus {b_explored} for BFS on this maze; the "
                    "heuristic gives little benefit here, so BFS is a simple, adequate choice for "
                    "small or multi-path mazes."
                )

        fastest = min(solved, key=lambda a: time_stats[a]["mean"])
        recs.append(
            f"{fastest.upper()} had the lowest mean search time "
            f"({time_stats[fastest]['mean'] * 1000:.3f} ms over {time_stats[fastest]['runs']} run(s))."
        )

        fewest = min(solved, key=lambda a: explored[a])
        recs.append(f"{fewest.upper()} explored the fewest nodes ({explored[fewest]}).")

        lightest = min(solved, key=lambda a: space[a]["peak_memory_bytes"])
        recs.append(
            f"{lightest.upper()} used the least peak memory "
            f"({space[lightest]['peak_memory_bytes']} bytes)."
        )
        return recs

    @staticmethod
    def _error(message: str) -> dict:
        return {"success": False, "error": message, "recommendations": []}

    @staticmethod
    def _complexity_error(message: str) -> dict:
        return {
            "success": False,
            "error": message,
            "complexity_score": 0.0,
            "path_length": 0,
            "branch_points": 0,
            "dead_ends": 0,
            "difficulty_level": "Unknown",
        }
