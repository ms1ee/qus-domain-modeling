"""Algorithm performance comparison and maze complexity evaluation."""

from __future__ import annotations

import statistics
from typing import Any, Dict, List, Optional, Sequence

import numpy as np

from algorithms.bfs_solver import BFSSolver
from algorithms.common import iter_open_neighbors, normalize_point, validate_maze_array
from path_finder import PathFinder

SUPPORTED_ALGORITHMS = ("dfs", "bfs", "astar")
ALGORITHM_ALIASES = {"a*": "astar", "a_star": "astar", "a-star": "astar"}
DIFFICULTY_THRESHOLDS = ((30.0, "easy"), (15.0, "medium"))


class PerformanceAnalyzer:
    """Compares pathfinding algorithms on a fixed maze."""

    def __init__(self) -> None:
        self.name = "PerformanceAnalyzer"
        self.iterations = 1

    def compare_algorithms(
        self,
        maze_matrix,
        start_point,
        end_point,
        algorithms: Sequence[str],
        iterations: int,
    ) -> Dict[str, Any]:
        """Run each algorithm ``iterations`` times and build a comparison report."""
        try:
            validate_maze_array(maze_matrix)
            names = self._normalize_algorithms(algorithms)
            iters = self._normalize_iterations(iterations)
        except (TypeError, ValueError) as exc:
            return self._failure(str(exc))

        self.iterations = iters
        finder = PathFinder()
        time_stats: Dict[str, Dict[str, float]] = {}
        explored: Dict[str, int] = {}
        lengths: Dict[str, int] = {}
        peaks: Dict[str, int] = {}
        found: Dict[str, bool] = {}

        for name in names:
            times: List[float] = []
            outcome: Dict[str, Any] = {}
            for _ in range(iters):
                outcome = finder.solve(name, maze_matrix, start_point, end_point)
                if outcome["error"]:
                    return self._failure(f"{name}: {outcome['error']}")
                times.append(float(outcome["search_time"]))
            time_stats[name] = {
                "mean": statistics.fmean(times),
                "min": min(times),
                "max": max(times),
                "stdev": statistics.stdev(times) if len(times) > 1 else 0.0,
                "iterations": iters,
            }
            explored[name] = int(outcome["explored_nodes_count"])
            lengths[name] = int(outcome["path_length"])
            peaks[name] = int(outcome["frontier_peak"])
            found[name] = bool(outcome["found_solution"])

        space = {
            name: {
                "peak_frontier_size": peaks[name],
                "nodes_explored": explored[name],
                "model": {
                    "dfs": "O(depth) stack plus visited matrix",
                    "bfs": "O(width) queue plus visited matrix",
                    "astar": "O(open set) priority queue plus visited matrix",
                }[name],
            }
            for name in names
        }

        recommendations = self._build_recommendations(
            names, found, lengths, explored, time_stats, peaks
        )
        return {
            "success": True,
            "error": None,
            "algorithms": names,
            "iterations": iters,
            "time_statistics": time_stats,
            "explored_nodes_comparison": explored,
            "path_length_comparison": lengths,
            "found_solution": found,
            "space_complexity": space,
            "recommendations": recommendations,
        }

    @staticmethod
    def _failure(message: str) -> Dict[str, Any]:
        return {
            "success": False,
            "error": message,
            "algorithms": [],
            "iterations": 0,
            "time_statistics": {},
            "explored_nodes_comparison": {},
            "path_length_comparison": {},
            "found_solution": {},
            "space_complexity": {},
            "recommendations": [],
        }

    @staticmethod
    def _normalize_algorithms(algorithms) -> List[str]:
        if isinstance(algorithms, (str, bytes)) or algorithms is None:
            raise ValueError("algorithms must be a non-empty list of algorithm names")
        try:
            items = list(algorithms)
        except TypeError as exc:
            raise ValueError("algorithms must be a non-empty list of algorithm names") from exc
        if not items:
            raise ValueError("algorithms must be a non-empty list of algorithm names")
        names: List[str] = []
        for item in items:
            if not isinstance(item, str):
                raise ValueError(f"algorithm names must be strings, got {item!r}")
            key = item.strip().lower()
            key = ALGORITHM_ALIASES.get(key, key)
            if key not in SUPPORTED_ALGORITHMS:
                raise ValueError(
                    f"unsupported algorithm {item!r}; choose from {', '.join(SUPPORTED_ALGORITHMS)}"
                )
            if key not in names:
                names.append(key)
        return names

    @staticmethod
    def _normalize_iterations(iterations) -> int:
        if isinstance(iterations, bool) or not isinstance(iterations, (int, np.integer)):
            raise ValueError("iterations must be an integer")
        if iterations < 1:
            raise ValueError("iterations must be at least 1")
        return int(iterations)

    @staticmethod
    def _build_recommendations(
        names: List[str],
        found: Dict[str, bool],
        lengths: Dict[str, int],
        explored: Dict[str, int],
        time_stats: Dict[str, Dict[str, float]],
        peaks: Dict[str, int],
    ) -> List[str]:
        recs: List[str] = []
        found_names = [n for n in names if found[n]]
        if not found_names:
            recs.append(
                "No algorithm found a path; verify that the end point is reachable from the start point."
            )
            return recs

        shortest = min(lengths[n] for n in found_names)
        optimal = [n for n in found_names if lengths[n] == shortest]
        recs.append(
            f"Shortest path length {shortest} was found by: {', '.join(optimal)}."
        )

        if "dfs" in found_names and lengths["dfs"] > shortest:
            recs.append(
                f"DFS path is {lengths['dfs'] - shortest} cells longer than the optimal path; "
                "use DFS when any valid path is acceptable and memory is limited."
            )

        if "bfs" in found_names and "bfs" in optimal:
            recs.append(
                "BFS guarantees the shortest path, so it suits multi-path mazes where optimality matters."
            )

        if "bfs" in found_names and "astar" in found_names and explored["bfs"] > 0:
            ratio = explored["astar"] / explored["bfs"]
            saving = (1.0 - ratio) * 100.0
            if ratio <= 0.5:
                recs.append(
                    f"A* explored {explored['astar']} nodes versus {explored['bfs']} for BFS "
                    f"({saving:.0f}% fewer) while keeping the optimal length; prefer A* for larger or complex mazes."
                )
            elif ratio < 1.0:
                recs.append(
                    f"A* explored {explored['astar']} nodes versus {explored['bfs']} for BFS "
                    f"({saving:.0f}% fewer); savings are modest, so BFS is fine for small mazes."
                )
            else:
                recs.append(
                    f"A* did not reduce explored nodes on this maze ({explored['astar']} vs {explored['bfs']} for BFS); "
                    "BFS is sufficient here."
                )

        fastest = min(found_names, key=lambda n: time_stats[n]["mean"])
        recs.append(
            f"Lowest mean search time: {fastest} ({time_stats[fastest]['mean'] * 1000:.3f} ms)."
        )

        leanest = min(found_names, key=lambda n: peaks[n])
        recs.append(
            f"Lowest peak frontier size: {leanest} ({peaks[leanest]} nodes), indicating the lowest memory use."
        )
        return recs


class ComplexityEvaluator:
    """Scores how demanding a maze is to solve."""

    def __init__(self) -> None:
        self.name = "ComplexityEvaluator"

    def evaluate(
        self,
        maze_matrix,
        start_point: Optional[Sequence[int]] = None,
        end_point: Optional[Sequence[int]] = None,
    ) -> Dict[str, Any]:
        """Compute path length, branch and dead-end counts, score and difficulty.

        The score is ``100 * path_length / open_cells``: a longer solution
        in a smaller open area is more demanding. Branch points (3+ open
        neighbours) and dead ends (1 open neighbour) are reported as
        statistics and are not part of the score.
        """
        try:
            validate_maze_array(maze_matrix)
        except (TypeError, ValueError) as exc:
            return self._failure(str(exc))

        open_mask = maze_matrix == 0
        open_cells = int(open_mask.sum())
        if open_cells == 0:
            return self._failure("maze has no path cells")

        try:
            open_coords = np.argwhere(open_mask)
            if start_point is None:
                start = (int(open_coords[0][0]), int(open_coords[0][1]))
            else:
                start = normalize_point(start_point, "start_point", maze_matrix.shape)
            if end_point is None:
                end = (int(open_coords[-1][0]), int(open_coords[-1][1]))
            else:
                end = normalize_point(end_point, "end_point", maze_matrix.shape)
        except ValueError as exc:
            return self._failure(str(exc))

        padded = np.pad(open_mask.astype(np.int32), 1)
        neighbor_counts = (
            padded[:-2, 1:-1] + padded[2:, 1:-1] + padded[1:-1, :-2] + padded[1:-1, 2:]
        )
        branch_points = int(np.sum(open_mask & (neighbor_counts >= 3)))
        dead_ends = int(np.sum(open_mask & (neighbor_counts == 1)))

        try:
            search = BFSSolver().solve(maze_matrix, start, end)
        except (TypeError, ValueError) as exc:
            return self._failure(str(exc))

        if not search.found:
            return {
                "success": True,
                "error": None,
                "complexity_score": 0.0,
                "path_length": 0,
                "branch_point_count": branch_points,
                "dead_end_count": dead_ends,
                "difficulty_level": "unsolvable",
                "statistics": {
                    "open_cells": open_cells,
                    "wall_cells": int(maze_matrix.size - open_cells),
                    "path_found": False,
                    "shape": [int(maze_matrix.shape[0]), int(maze_matrix.shape[1])],
                },
            }

        path_length = search.path_length
        score = round(100.0 * path_length / open_cells, 2)
        difficulty = "hard"
        for threshold, label in DIFFICULTY_THRESHOLDS:
            if score >= threshold:
                difficulty = label
                break

        return {
            "success": True,
            "error": None,
            "complexity_score": score,
            "path_length": path_length,
            "branch_point_count": branch_points,
            "dead_end_count": dead_ends,
            "difficulty_level": difficulty,
            "statistics": {
                "open_cells": open_cells,
                "wall_cells": int(maze_matrix.size - open_cells),
                "path_found": True,
                "start_point": [start[0], start[1]],
                "end_point": [end[0], end[1]],
                "shape": [int(maze_matrix.shape[0]), int(maze_matrix.shape[1])],
            },
        }

    @staticmethod
    def _failure(message: str) -> Dict[str, Any]:
        return {
            "success": False,
            "error": message,
            "complexity_score": 0.0,
            "path_length": 0,
            "branch_point_count": 0,
            "dead_end_count": 0,
            "difficulty_level": None,
            "statistics": {},
        }
