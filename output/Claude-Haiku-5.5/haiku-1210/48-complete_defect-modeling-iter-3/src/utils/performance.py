"""Performance analysis: algorithm comparison and maze complexity evaluation."""

from __future__ import annotations

from typing import Any, Dict, List, Optional

import numpy as np

from algorithms.bfs_solver import BFSSolver
from config import (
    DEFAULT_COMPLEXITY_WEIGHTS,
    DEFAULT_ITERATIONS,
    DIFFICULTY_LEVELS,
    MIN_COMPARISON_ALGORITHMS,
    PATH_VALUE,
    SUPPORTED_SOLVERS,
)
from maze_validator import MazeValidator
from path_finder import PathFinder


def _validate_iterations(value) -> int:
    if isinstance(value, bool) or not isinstance(value, (int, np.integer)) or value < 1:
        raise ValueError(f"iterations must be a positive integer, got {value!r}")
    return int(value)


def _stats(values: List[float]) -> Dict[str, float]:
    arr = np.asarray(values, dtype=float)
    return {
        "mean": float(arr.mean()),
        "std": float(arr.std()),
        "min": float(arr.min()),
        "max": float(arr.max()),
        "median": float(np.median(arr)),
    }


def _failed_report(message: str) -> Dict[str, Any]:
    return {
        "success": False,
        "error": message,
        "iterations": 0,
        "algorithms": [],
        "time_statistics": {},
        "node_count_comparison": {},
        "path_length_comparison": {},
        "recommendations": [],
    }


class PerformanceAnalyzer:
    """Compare pathfinding algorithms on a maze.

    Attributes:
        iterations: Default number of timed runs per algorithm.
    """

    def __init__(self, iterations: int = DEFAULT_ITERATIONS) -> None:
        self.iterations = _validate_iterations(iterations)
        self.path_finder = PathFinder()
        self.validator = MazeValidator()

    def compare_algorithms(
        self,
        maze_matrix,
        start_point,
        end_point,
        algorithms,
        iterations: Optional[int] = None,
    ) -> Dict[str, Any]:
        """Run each algorithm repeatedly and build a comparison report.

        Returns:
            dict with success, error, iterations, algorithms, time_statistics,
            node_count_comparison, path_length_comparison and recommendations
            (list[str]).
        """
        try:
            runs = self.iterations if iterations is None else _validate_iterations(iterations)
        except ValueError as exc:
            return _failed_report(str(exc))

        if not isinstance(algorithms, (list, tuple)):
            return _failed_report("algorithms must be a list such as ['dfs', 'bfs', 'astar']")

        names: List[str] = []
        for algo in algorithms:
            if not isinstance(algo, str) or algo.strip().lower() not in SUPPORTED_SOLVERS:
                return _failed_report(
                    f"Unsupported algorithm {algo!r}; supported: {', '.join(SUPPORTED_SOLVERS)}"
                )
            key = algo.strip().lower()
            if key not in names:
                names.append(key)

        if len(names) < MIN_COMPARISON_ALGORITHMS:
            return _failed_report(
                f"At least {MIN_COMPARISON_ALGORITHMS} distinct algorithms are required for comparison"
            )

        validation = self.validator.validate(maze_matrix, start_point, end_point)
        if not validation["valid"]:
            return _failed_report("; ".join(validation["error_messages"]))

        time_stats: Dict[str, Dict[str, float]] = {}
        node_stats: Dict[str, Dict[str, float]] = {}
        length_stats: Dict[str, Dict[str, Any]] = {}

        for name in names:
            times: List[float] = []
            nodes: List[int] = []
            lengths: List[int] = []
            founds: List[bool] = []
            for _ in range(runs):
                res = self.path_finder.solve(name, maze_matrix, start_point, end_point)
                if res["error"]:
                    return _failed_report(res["error"])
                times.append(res["search_time"])
                nodes.append(res["explored_nodes_count"])
                lengths.append(res["path_length"])
                founds.append(res["found_solution"])

            time_stats[name] = _stats(times)
            node_stats[name] = _stats(nodes)
            length_stats[name] = {
                "path_length": int(lengths[-1]),
                "found_solution": bool(founds[-1]),
                "is_shortest": None,
            }

        found_names = [n for n in names if length_stats[n]["found_solution"]]
        if found_names:
            shortest = min(length_stats[n]["path_length"] for n in found_names)
            for n in found_names:
                length_stats[n]["is_shortest"] = length_stats[n]["path_length"] == shortest

        if "bfs" in node_stats and node_stats["bfs"]["mean"] > 0:
            bfs_mean = node_stats["bfs"]["mean"]
            for n in names:
                node_stats[n]["ratio_to_bfs"] = node_stats[n]["mean"] / bfs_mean

        recommendations = self._build_recommendations(
            names, found_names, time_stats, node_stats, length_stats
        )

        return {
            "success": True,
            "error": None,
            "iterations": runs,
            "algorithms": names,
            "time_statistics": time_stats,
            "node_count_comparison": node_stats,
            "path_length_comparison": length_stats,
            "recommendations": recommendations,
        }

    @staticmethod
    def _build_recommendations(names, found_names, time_stats, node_stats, length_stats) -> List[str]:
        recs: List[str] = []
        if not found_names:
            recs.append(
                "No algorithm found a path between start and end; verify that the maze is connected."
            )
            return recs

        fastest = min(found_names, key=lambda n: time_stats[n]["mean"])
        recs.append(
            f"Fastest on this maze: {fastest} (mean {time_stats[fastest]['mean']:.6f} s)."
        )

        fewest = min(found_names, key=lambda n: node_stats[n]["mean"])
        recs.append(
            f"Fewest nodes explored: {fewest} (mean {node_stats[fewest]['mean']:.1f} nodes)."
        )

        shortest = min(length_stats[n]["path_length"] for n in found_names)
        optimal = [n for n in found_names if length_stats[n]["path_length"] == shortest]
        recs.append(f"Shortest path length {shortest} achieved by: {', '.join(optimal)}.")

        for n in found_names:
            extra = length_stats[n]["path_length"] - shortest
            if extra > 0:
                recs.append(
                    f"{n} returned a path {extra} cell(s) longer than optimal; "
                    "avoid it when path quality matters."
                )

        if "astar" in names and "bfs" in names:
            recs.append(
                "A* returns an optimal path like BFS while usually exploring fewer nodes; "
                "prefer A* for large or complex mazes."
            )
        elif "bfs" in names and "astar" not in names:
            recs.append("BFS guarantees the shortest path; use it on multi-path mazes.")
        if "dfs" in names and "dfs" in found_names and length_stats["dfs"]["is_shortest"] is False:
            recs.append(
                "DFS is memory-light and suitable for single-path mazes, but not for shortest paths."
            )
        return recs


class ComplexityEvaluator:
    """Assess how complex a maze is.

    Attributes:
        scoring_weights: Weights for path length, branch points and dead ends.
    """

    def __init__(self, scoring_weights: Optional[Dict[str, float]] = None) -> None:
        weights = dict(DEFAULT_COMPLEXITY_WEIGHTS)
        if scoring_weights:
            for key, value in scoring_weights.items():
                if key not in weights:
                    raise ValueError(f"Unknown scoring weight '{key}'")
                if not isinstance(value, (int, float)) or value < 0:
                    raise ValueError(f"Scoring weight '{key}' must be a non-negative number")
                weights[key] = float(value)
        if sum(weights.values()) <= 0:
            raise ValueError("At least one scoring weight must be positive")
        self.scoring_weights = weights
        self.validator = MazeValidator()

    def evaluate(self, maze_matrix, start_point=None, end_point=None) -> Dict[str, Any]:
        """Evaluate maze complexity.

        If start/end are omitted, the top-left and bottom-right open cells are used.

        Returns:
            dict with success, error, complexity_score (0-100), path_length,
            path_found, branch_point_count, dead_end_count, open_cell_count,
            difficulty_level.
        """
        report: Dict[str, Any] = {
            "success": False,
            "error": None,
            "complexity_score": 0.0,
            "path_length": 0,
            "path_found": False,
            "branch_point_count": 0,
            "dead_end_count": 0,
            "open_cell_count": 0,
            "difficulty_level": None,
        }

        validation = self.validator.validate(maze_matrix, start_point, end_point, check_connectivity=False)
        if not validation["valid"]:
            report["error"] = "; ".join(validation["error_messages"])
            return report

        grid = np.asarray(maze_matrix)
        open_mask = grid == PATH_VALUE
        open_count = int(np.count_nonzero(open_mask))
        if open_count == 0:
            report["error"] = "Maze has no open cells"
            return report

        rows, cols = grid.shape
        open_coords = np.argwhere(open_mask)
        if start_point is None:
            start = (0, 0) if open_mask[0, 0] else tuple(int(v) for v in open_coords[0])
        else:
            start = (int(start_point[0]), int(start_point[1]))
        if end_point is None:
            end = (rows - 1, cols - 1) if open_mask[rows - 1, cols - 1] else tuple(
                int(v) for v in open_coords[-1]
            )
        else:
            end = (int(end_point[0]), int(end_point[1]))

        outcome = BFSSolver().solve(grid, list(start), list(end))
        path_length = outcome.path_length if outcome.found else 0

        padded = np.pad(open_mask.astype(np.int32), 1, mode="constant", constant_values=0)
        neighbors = (
            padded[:-2, 1:-1] + padded[2:, 1:-1] + padded[1:-1, :-2] + padded[1:-1, 2:]
        )
        branch_count = int(np.count_nonzero(open_mask & (neighbors >= 3)))
        dead_end_count = int(np.count_nonzero(open_mask & (neighbors == 1)))

        path_ratio = path_length / open_count
        branch_ratio = branch_count / open_count
        dead_ratio = dead_end_count / open_count
        components = {
            "path_length": min(1.0, path_ratio * 5.0),
            "branch_points": min(1.0, branch_ratio * 5.0),
            "dead_ends": min(1.0, dead_ratio * 5.0),
        }
        total_weight = sum(self.scoring_weights.values())
        score = 100.0 * sum(
            self.scoring_weights[k] * components[k] for k in components
        ) / total_weight

        difficulty = DIFFICULTY_LEVELS[-1][1]
        for limit, label in DIFFICULTY_LEVELS:
            if score < limit:
                difficulty = label
                break

        report.update(
            success=True,
            complexity_score=float(round(score, 2)),
            path_length=int(path_length),
            path_found=bool(outcome.found),
            branch_point_count=branch_count,
            dead_end_count=dead_end_count,
            open_cell_count=open_count,
            difficulty_level=difficulty,
        )
        return report
