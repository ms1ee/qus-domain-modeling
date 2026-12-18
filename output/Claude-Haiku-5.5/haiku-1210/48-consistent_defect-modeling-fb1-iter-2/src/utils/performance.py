"""Performance comparison and maze complexity evaluation."""

from __future__ import annotations

import statistics
from typing import Any, Dict, List, Optional, Tuple

import numpy as np

from algorithms import bfs_solver
from algorithms.common import check_endpoints, validate_matrix
from config import CONFIG, PATH, SOLVER_ALGORITHMS, Config
from path_finder import PathFinder

SPACE_COMPLEXITY: Dict[str, Dict[str, Any]] = {
    "dfs": {
        "time": "O(V + E)",
        "space": "O(V) for the stack and visited set",
        "guarantees_shortest_path": False,
    },
    "bfs": {
        "time": "O(V + E)",
        "space": "O(V) for the queue and parent map",
        "guarantees_shortest_path": True,
    },
    "astar": {
        "time": "O(E log V) with Manhattan heuristic",
        "space": "O(V) for the open heap and g-scores",
        "guarantees_shortest_path": True,
    },
}

# Static guidance reflecting the intrinsic characteristics of each algorithm.
CHARACTERISTIC_RECOMMENDATIONS: Dict[str, str] = {
    "dfs": (
        "DFS (characteristic): uses little memory and is efficient when a single "
        "path is enough, e.g. tree-like single-path mazes; it does not guarantee "
        "the shortest path."
    ),
    "bfs": (
        "BFS (characteristic): guarantees the shortest path, so it is suitable for "
        "multi-path mazes where the shortest route matters."
    ),
    "astar": (
        "A* (characteristic): guarantees an optimal path like BFS while using a "
        "heuristic to explore fewer nodes, so it is suitable for large or complex "
        "mazes."
    ),
}


def _summarize(values: List[float]) -> Dict[str, float]:
    if not values:
        return {"mean": 0.0, "min": 0.0, "max": 0.0, "std": 0.0}
    return {
        "mean": float(statistics.mean(values)),
        "min": float(min(values)),
        "max": float(max(values)),
        "std": float(statistics.pstdev(values)) if len(values) > 1 else 0.0,
    }


class PerformanceAnalyzer:
    """Compare pathfinding algorithms on a maze."""

    def __init__(self, iterations: int = 3, config: Optional[Config] = None) -> None:
        self.config = config or CONFIG
        self.iterations = iterations
        self.finder = PathFinder()

    def compare_algorithms(
        self,
        maze_matrix: Any,
        start_point: Any,
        end_point: Any,
        algorithms: Any = None,
        iterations: Any = None,
    ) -> Dict[str, Any]:
        """Run each algorithm several times and build a comparison report.

        Returns:
            dict with ``success``, ``time_statistics``, ``explored_nodes``,
            ``path_lengths``, ``space_complexity``, ``recommendations`` (list of
            str), ``report`` (text) and ``error``.
        """
        try:
            matrix = validate_matrix(maze_matrix)
            start, end = check_endpoints(matrix, start_point, end_point)
            algos = self._normalize_algorithms(algorithms)
            runs = self._validate_iterations(
                self.iterations if iterations is None else iterations
            )
        except (TypeError, ValueError) as exc:
            return self._failure(str(exc))

        raw: Dict[str, Dict[str, List[float]]] = {}
        for algo in algos:
            samples = {"time": [], "explored": [], "length": [], "found": []}
            for _ in range(runs):
                res = self.finder.solve(algo, matrix, start, end)
                if not res["success"]:
                    return self._failure(res["error"])
                samples["time"].append(res["search_time"])
                samples["explored"].append(float(res["explored_nodes_count"]))
                samples["length"].append(float(res["path_length"]))
                samples["found"].append(bool(res["found_solution"]))
            raw[algo] = samples

        found_any = any(all(raw[a]["found"]) for a in algos)
        time_statistics = {}
        explored_nodes = {}
        path_lengths = {}
        summary: Dict[str, Dict[str, float]] = {}
        for algo in algos:
            t_stats = _summarize(raw[algo]["time"])
            e_stats = _summarize(raw[algo]["explored"])
            l_stats = _summarize(raw[algo]["length"])
            time_statistics[algo] = {**t_stats, "runs": runs}
            explored_nodes[algo] = e_stats["mean"]
            path_lengths[algo] = l_stats["mean"]
            summary[algo] = {
                "mean_time": t_stats["mean"],
                "mean_explored": e_stats["mean"],
                "mean_length": l_stats["mean"],
                "found": all(raw[algo]["found"]),
            }

        space = {algo: dict(SPACE_COMPLEXITY[algo]) for algo in algos}
        recommendations = self._recommend(summary, found_any)
        report = self._format_report(algos, summary, recommendations, runs)

        return {
            "success": True,
            "algorithms": algos,
            "iterations": runs,
            "found_solution": found_any,
            "time_statistics": time_statistics,
            "explored_nodes": explored_nodes,
            "path_lengths": path_lengths,
            "space_complexity": space,
            "recommendations": recommendations,
            "report": report,
            "error": None,
        }

    # ------------------------------------------------------------------
    @staticmethod
    def _normalize_algorithms(algorithms: Any) -> List[str]:
        if algorithms is None:
            algorithms = ["dfs", "bfs", "astar"]
        if isinstance(algorithms, str) or not isinstance(algorithms, (list, tuple)):
            raise TypeError("algorithms must be a list of algorithm names")
        result: List[str] = []
        for item in algorithms:
            if not isinstance(item, str):
                raise TypeError("algorithm names must be strings")
            name = item.strip().lower()
            if name not in SOLVER_ALGORITHMS:
                raise ValueError(
                    f"unsupported algorithm {item!r}; choose from dfs, bfs, astar"
                )
            if name not in result:
                result.append(name)
        if len(result) < 2:
            raise ValueError("at least two distinct algorithms are required for comparison")
        return result

    @staticmethod
    def _validate_iterations(iterations: Any) -> int:
        if isinstance(iterations, bool) or not isinstance(iterations, (int, np.integer)):
            raise TypeError("iterations must be an integer")
        if iterations < 1:
            raise ValueError("iterations must be at least 1")
        return int(iterations)

    @staticmethod
    def _recommend(summary: Dict[str, Dict[str, float]], found_any: bool) -> List[str]:
        if not found_any:
            return ["No path exists between start and end; no algorithm can find a solution."]
        algos = list(summary)
        recs: List[str] = []

        # Data-driven recommendations.
        fastest = min(algos, key=lambda a: summary[a]["mean_time"])
        recs.append(
            f"Fastest average search time: {fastest.upper()} "
            f"({summary[fastest]['mean_time']:.6f} s); choose it when speed matters most."
        )
        fewest = min(algos, key=lambda a: summary[a]["mean_explored"])
        recs.append(
            f"Fewest explored nodes: {fewest.upper()} "
            f"({summary[fewest]['mean_explored']:.1f} nodes on average)."
        )

        shortest = min(summary[a]["mean_length"] for a in algos)
        optimal = [a for a in algos if summary[a]["mean_length"] == shortest]
        if len(optimal) == len(algos):
            recs.append(
                f"All algorithms returned paths of equal length ({shortest:.0f} cells) on this maze."
            )
        else:
            recs.append(
                "Shortest path length "
                f"{shortest:.0f} cells achieved by: {', '.join(a.upper() for a in optimal)}."
            )

        if "bfs" in summary and "astar" in summary:
            bfs_explored = summary["bfs"]["mean_explored"]
            ratio = summary["astar"]["mean_explored"] / bfs_explored if bfs_explored else 1.0
            if ratio < 0.5:
                recs.append(
                    f"A* explored only {ratio * 100:.0f}% of BFS's nodes while returning an "
                    "equally short path; prefer A* for large or complex mazes."
                )
            elif ratio < 0.8:
                recs.append(
                    f"A* explored {ratio * 100:.0f}% of BFS's nodes; A* is a good default "
                    "for complex mazes that need the shortest path."
                )
            else:
                recs.append(
                    f"On this maze A* explores {ratio * 100:.0f}% of BFS's nodes, so the gain "
                    "is small; BFS is simple and reliable for finding shortest paths in "
                    "multi-path mazes."
                )

        if "dfs" in summary:
            if "dfs" in optimal:
                recs.append(
                    "DFS happened to find a shortest-length path here, but it does not "
                    "guarantee this; use it for existence checks or tree-like mazes with "
                    "tight memory."
                )
            else:
                recs.append(
                    f"DFS path is {summary['dfs']['mean_length']:.0f} cells versus the optimal "
                    f"{shortest:.0f}; DFS does not guarantee the shortest path, so use it "
                    "when any path suffices or memory is limited."
                )

        # Characteristic recommendations for each compared algorithm.
        for algo in algos:
            recs.append(CHARACTERISTIC_RECOMMENDATIONS[algo])
        return recs

    @staticmethod
    def _format_report(
        algos: List[str],
        summary: Dict[str, Dict[str, float]],
        recommendations: List[str],
        runs: int,
    ) -> str:
        lines = [f"Algorithm performance comparison ({runs} iteration(s))", ""]
        lines.append(f"{'algorithm':<10}{'mean time (s)':>16}{'explored':>12}{'path length':>14}")
        for algo in algos:
            s = summary[algo]
            lines.append(
                f"{algo:<10}{s['mean_time']:>16.6f}{s['mean_explored']:>12.1f}"
                f"{s['mean_length']:>14.1f}"
            )
        lines.append("")
        lines.append("Recommendations:")
        lines.extend(f"- {rec}" for rec in recommendations)
        return "\n".join(lines)

    @staticmethod
    def _failure(message: str) -> Dict[str, Any]:
        return {
            "success": False,
            "algorithms": [],
            "iterations": 0,
            "found_solution": False,
            "time_statistics": {},
            "explored_nodes": {},
            "path_lengths": {},
            "space_complexity": {},
            "recommendations": [],
            "report": "",
            "error": message,
        }


class ComplexityEvaluator:
    """Assess how complex a maze is for solving."""

    def __init__(self, name: str = "default", config: Optional[Config] = None) -> None:
        self.name = name
        self.config = config or CONFIG

    @staticmethod
    def _resolve_endpoints(
        matrix: np.ndarray, start_point: Any, end_point: Any
    ) -> Tuple[Tuple[int, int], Tuple[int, int]]:
        """Resolve start/end, defaulting missing ones to the first/last open cell."""
        coords = np.argwhere(matrix == PATH)
        first = (int(coords[0][0]), int(coords[0][1]))
        last = (int(coords[-1][0]), int(coords[-1][1]))

        if start_point is None and end_point is None:
            return first, last
        if start_point is None:
            _, end = check_endpoints(matrix, first, end_point)
            return first, end
        if end_point is None:
            start, _ = check_endpoints(matrix, start_point, last)
            return start, last
        return check_endpoints(matrix, start_point, end_point)

    def evaluate(
        self, maze_matrix: Any, start_point: Any = None, end_point: Any = None
    ) -> Dict[str, Any]:
        """Compute the complexity report for a maze.

        Start and end default to the first and last open cells (row-major).
        Complexity score = 50 * (decision density + path ratio) scaled by
        ``min(1, reference_cells / maze_cells)`` so that larger mazes with the
        same structure receive lower scores.

        Returns:
            dict with ``success``, ``complexity_score``, ``path_length``,
            ``branch_points``, ``dead_ends``, ``difficulty_level``,
            ``open_cells``, ``maze_cells``, ``path_found``, ``details`` and
            ``error``.
        """
        try:
            matrix = validate_matrix(maze_matrix)
        except (TypeError, ValueError) as exc:
            return self._failure(str(exc))

        mask = matrix == PATH
        open_count = int(mask.sum())
        if open_count == 0:
            return self._failure("maze contains no open path cells")

        try:
            start, end = self._resolve_endpoints(matrix, start_point, end_point)
        except (TypeError, ValueError) as exc:
            return self._failure(str(exc))

        padded = np.pad(mask.astype(np.int32), 1, mode="constant")
        degree = (
            padded[:-2, 1:-1]
            + padded[2:, 1:-1]
            + padded[1:-1, :-2]
            + padded[1:-1, 2:]
        ) * mask.astype(np.int32)
        branch_points = int(np.count_nonzero(degree >= 3))
        dead_ends = int(np.count_nonzero(degree == 1))

        search = bfs_solver.solve(matrix, start, end)
        path_found = bool(search["found_solution"])
        path_length = int(search["path_length"]) if path_found else 0

        side = max(matrix.shape)
        maze_cells = max(1, (side - 1) // 2)
        reference = float(self.config.get("complexity_reference_cells", 10))
        size_factor = min(1.0, reference / maze_cells)

        density = (branch_points + dead_ends) / open_count
        path_ratio = path_length / open_count
        raw_score = 50.0 * (density + path_ratio)
        score = round(raw_score * size_factor, 2)

        thresholds = self.config.get("difficulty_thresholds", {"medium": 4.0, "hard": 10.0})
        if score >= float(thresholds["hard"]):
            difficulty = "Hard"
        elif score >= float(thresholds["medium"]):
            difficulty = "Medium"
        else:
            difficulty = "Easy"

        return {
            "success": True,
            "name": self.name,
            "complexity_score": float(score),
            "path_length": path_length,
            "branch_points": branch_points,
            "dead_ends": dead_ends,
            "difficulty_level": difficulty,
            "open_cells": open_count,
            "maze_cells": maze_cells,
            "path_found": path_found,
            "start_point": [start[0], start[1]],
            "end_point": [end[0], end[1]],
            "details": {
                "decision_density": float(density),
                "path_ratio": float(path_ratio),
                "size_factor": float(size_factor),
            },
            "error": None,
        }

    @staticmethod
    def _failure(message: str) -> Dict[str, Any]:
        return {
            "success": False,
            "complexity_score": 0.0,
            "path_length": 0,
            "branch_points": 0,
            "dead_ends": 0,
            "difficulty_level": None,
            "open_cells": 0,
            "maze_cells": 0,
            "path_found": False,
            "start_point": None,
            "end_point": None,
            "details": {},
            "error": message,
        }
