"""Algorithm performance comparison and maze complexity evaluation."""
from __future__ import annotations

import statistics
from typing import List, Optional

import numpy as np

from algorithms.common import OPEN_CELL, open_neighbors
from maze_validator import MazeValidator
from path_finder import SUPPORTED_ALGORITHMS, PathFinder


class PerformanceAnalyzer:
    """Compares pathfinding algorithms and evaluates maze complexity."""

    def __init__(self, iterations: int = 3) -> None:
        self.iterations = iterations
        self.path_finder = PathFinder()
        self.validator = MazeValidator(strict_mode=False)

    def compare_algorithms(
        self,
        maze_matrix,
        start_point,
        end_point,
        algorithms=None,
        iterations=None,
    ) -> dict:
        """Run each algorithm several times and build a comparison report.

        Returns:
            dict with success, error_message, time_statistics,
            explored_nodes_comparison, path_length_comparison,
            found_solution, recommendations (list[str]) and recommendation (str).
        """
        try:
            return self._compare(maze_matrix, start_point, end_point, algorithms, iterations)
        except (TypeError, ValueError) as exc:
            return {
                "success": False,
                "error_message": str(exc),
                "time_statistics": {},
                "explored_nodes_comparison": {},
                "path_length_comparison": {},
                "found_solution": {},
                "recommendations": [],
                "recommendation": "",
            }

    def _compare(self, maze_matrix, start_point, end_point, algorithms, iterations) -> dict:
        if algorithms is None:
            algorithms = list(SUPPORTED_ALGORITHMS)
        if isinstance(algorithms, str):
            algorithms = [algorithms]
        if not isinstance(algorithms, (list, tuple)) or not algorithms:
            raise ValueError("algorithms must be a non-empty list of algorithm names")
        names: List[str] = []
        for algo in algorithms:
            if not isinstance(algo, str):
                raise TypeError("each algorithm must be a string")
            name = algo.strip().lower()
            if name not in SUPPORTED_ALGORITHMS:
                raise ValueError(
                    f"Unsupported algorithm '{algo}'. Choose from {list(SUPPORTED_ALGORITHMS)}"
                )
            if name not in names:
                names.append(name)

        iters = self.iterations if iterations is None else iterations
        if isinstance(iters, bool) or not isinstance(iters, (int, np.integer)) or iters < 1:
            raise ValueError("iterations must be a positive integer")
        iters = int(iters)

        validation = self.validator.validate(maze_matrix, start_point, end_point)
        if not validation["valid"]:
            raise ValueError("; ".join(validation["error_messages"]))
        maze = np.asarray(maze_matrix)

        time_stats = {}
        explored = {}
        lengths = {}
        found = {}
        for name in names:
            times: List[float] = []
            counts: List[int] = []
            lens: List[int] = []
            hits: List[bool] = []
            for _ in range(iters):
                res = self.path_finder.solve(name, maze, start_point, end_point)
                if res["error_message"]:
                    raise ValueError(res["error_message"])
                times.append(res["search_time"])
                counts.append(res["explored_nodes_count"])
                lens.append(res["path_length"])
                hits.append(res["found_solution"])
            time_stats[name] = {
                "mean": statistics.mean(times),
                "min": min(times),
                "max": max(times),
                "iterations": iters,
            }
            explored[name] = int(round(statistics.mean(counts)))
            lengths[name] = int(round(statistics.mean(lens)))
            found[name] = all(hits)

        recs = self._recommendations(names, time_stats, explored, lengths, found)
        return {
            "success": True,
            "error_message": None,
            "algorithms": names,
            "iterations": iters,
            "time_statistics": time_stats,
            "explored_nodes_comparison": explored,
            "path_length_comparison": lengths,
            "found_solution": found,
            "recommendations": recs,
            "recommendation": " ".join(recs),
        }

    @staticmethod
    def _recommendations(names, time_stats, explored, lengths, found) -> List[str]:
        recs: List[str] = []
        solvers = [n for n in names if found[n]]
        if not solvers:
            recs.append("No algorithm found a path between start and end; the maze may be disconnected.")
            return recs

        fastest = min(solvers, key=lambda n: time_stats[n]["mean"])
        recs.append(
            f"Fastest on this maze: {fastest.upper()} "
            f"({time_stats[fastest]['mean'] * 1000:.3f} ms mean)."
        )
        fewest = min(solvers, key=lambda n: explored[n])
        recs.append(f"Fewest nodes explored: {fewest.upper()} ({explored[fewest]} nodes).")

        shortest = min(lengths[n] for n in solvers)
        optimal = [n for n in solvers if lengths[n] == shortest]
        recs.append(
            f"Shortest path length: {shortest} cells, achieved by "
            f"{', '.join(n.upper() for n in optimal)}."
        )
        if "dfs" in solvers and lengths["dfs"] > shortest:
            recs.append("DFS path is not optimal; use BFS or A* when the shortest path is required.")
        if "astar" in optimal and "bfs" in solvers and explored["astar"] < explored["bfs"]:
            recs.append(
                "A* explores fewer nodes than BFS while keeping the optimal path; "
                "prefer A* for large or complex mazes."
            )
        if "bfs" in optimal and "astar" not in solvers:
            recs.append("BFS guarantees the shortest path; use it for multi-path mazes.")
        return recs

    def evaluate_complexity(self, maze_matrix, start_point=None, end_point=None) -> dict:
        """Evaluate maze complexity.

        If endpoints are omitted, the first and last open cells in row-major
        order are used.

        Returns:
            dict with success, complexity_score (0-100), path_length,
            branch_points, dead_ends, difficulty_level, open_cells,
            start_point, end_point and error_message.
        """
        try:
            return self._evaluate(maze_matrix, start_point, end_point)
        except (TypeError, ValueError) as exc:
            return {
                "success": False,
                "error_message": str(exc),
                "complexity_score": 0.0,
                "path_length": 0,
                "branch_points": 0,
                "dead_ends": 0,
                "difficulty_level": "Unknown",
            }

    def _evaluate(self, maze_matrix, start_point, end_point) -> dict:
        validation = self.validator.validate(maze_matrix)
        if not validation["valid"]:
            raise ValueError("; ".join(validation["error_messages"]))
        maze = np.asarray(maze_matrix).astype(np.uint8)
        open_positions = np.argwhere(maze == OPEN_CELL)
        open_count = int(open_positions.shape[0])
        if open_count == 0:
            raise ValueError("maze has no open cells")

        if start_point is None:
            start_point = [int(open_positions[0][0]), int(open_positions[0][1])]
        if end_point is None:
            end_point = [int(open_positions[-1][0]), int(open_positions[-1][1])]
        endpoint_check = self.validator.validate(maze, start_point, end_point)
        if not endpoint_check["valid"]:
            raise ValueError("; ".join(endpoint_check["error_messages"]))

        res = self.path_finder.solve("bfs", maze, start_point, end_point)
        if res["error_message"]:
            raise ValueError(res["error_message"])
        if not res["found_solution"]:
            raise ValueError("no path exists between start_point and end_point")
        path_length = int(res["path_length"])

        branch_points = 0
        dead_ends = 0
        for r, c in open_positions:
            degree = len(open_neighbors(maze, (int(r), int(c))))
            if degree >= 3:
                branch_points += 1
            elif degree == 1:
                dead_ends += 1

        path_ratio = path_length / open_count
        branch_ratio = branch_points / open_count
        dead_ratio = dead_ends / open_count
        score = 100.0 * (
            0.5 * min(1.0, path_ratio / 0.3)
            + 0.25 * min(1.0, branch_ratio / 0.2)
            + 0.25 * min(1.0, dead_ratio / 0.3)
        )
        score = round(score, 2)

        if score < 25:
            level = "Easy"
        elif score < 50:
            level = "Medium"
        elif score < 75:
            level = "Hard"
        else:
            level = "Expert"

        return {
            "success": True,
            "error_message": None,
            "complexity_score": score,
            "path_length": path_length,
            "branch_points": branch_points,
            "dead_ends": dead_ends,
            "difficulty_level": level,
            "open_cells": open_count,
            "start_point": list(start_point) if not isinstance(start_point, np.ndarray) else start_point.tolist(),
            "end_point": list(end_point) if not isinstance(end_point, np.ndarray) else end_point.tolist(),
        }
