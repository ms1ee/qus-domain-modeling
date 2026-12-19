"""Performance analysis: algorithm comparison and maze complexity assessment."""
from __future__ import annotations

from typing import Any, Dict, List, Optional, Sequence

import numpy as np

from maze_common import OPEN, coerce_point, ensure_grid, neighbors, normalize_algorithm
from path_finder import PathFinder

SUPPORTED_ALGORITHMS = ("dfs", "bfs", "astar")


def _summarize(values: Sequence[float]) -> Dict[str, float]:
    arr = np.asarray(values, dtype=float)
    return {"mean": float(arr.mean()), "min": float(arr.min()), "max": float(arr.max())}


class PerformanceAnalyzer:
    """Compares pathfinding algorithms and evaluates maze complexity."""

    def __init__(self, path_finder: Optional[PathFinder] = None) -> None:
        self.path_finder = path_finder if path_finder is not None else PathFinder()
        self.iterations = 1

    @staticmethod
    def _failure(message: str) -> Dict[str, Any]:
        return {
            "success": False,
            "error": message,
            "time_statistics": {},
            "explored_node_counts": {},
            "path_lengths": {},
            "found_solution": {},
            "recommendations": [],
        }

    def compare_algorithms(
        self,
        maze_matrix: Any,
        start_point: Any,
        end_point: Any,
        algorithms: Any = None,
        iterations: int = 3,
    ) -> Dict[str, Any]:
        """Run each algorithm `iterations` times and build a comparison report.

        Algorithm names may be "dfs", "bfs", "astar" or "A*" (case-insensitive).
        Returns dict with: success, error, time_statistics, explored_node_counts,
        path_lengths (each: algorithm -> {mean, min, max}), found_solution
        (algorithm -> bool) and recommendations (list[str]).
        """
        if algorithms is None:
            algorithms = list(SUPPORTED_ALGORITHMS)
        elif isinstance(algorithms, str):
            algorithms = [algorithms]
        try:
            algorithms = list(algorithms)
        except TypeError:
            return self._failure("algorithms must be a list of algorithm names")
        if not algorithms:
            return self._failure("at least one algorithm must be given")

        names: List[str] = []
        for algo in algorithms:
            name = normalize_algorithm(algo)
            if name not in SUPPORTED_ALGORITHMS:
                return self._failure(f"unsupported algorithm {algo!r}; choose from {list(SUPPORTED_ALGORITHMS)}")
            if name not in names:
                names.append(name)

        if isinstance(iterations, bool) or not isinstance(iterations, (int, np.integer)) or iterations < 1:
            return self._failure(f"iterations must be a positive integer, got {iterations!r}")
        self.iterations = int(iterations)

        try:
            grid = ensure_grid(maze_matrix)
        except ValueError as exc:
            return self._failure(str(exc))

        time_stats: Dict[str, Dict[str, float]] = {}
        explored: Dict[str, Dict[str, float]] = {}
        lengths: Dict[str, Dict[str, float]] = {}
        found: Dict[str, bool] = {}
        for name in names:
            times, nodes, lens, flags = [], [], [], []
            for _ in range(self.iterations):
                res = self.path_finder.solve(name, grid, start_point, end_point)
                if res.get("error"):
                    return self._failure(f"{name}: {res['error']}")
                times.append(res["search_time"])
                nodes.append(res["explored_nodes_count"])
                lens.append(res["path_length"])
                flags.append(res["found_solution"])
            time_stats[name] = _summarize(times)
            explored[name] = _summarize(nodes)
            lengths[name] = _summarize(lens)
            found[name] = bool(flags[0])

        return {
            "success": True,
            "error": None,
            "algorithms": names,
            "iterations": self.iterations,
            "time_statistics": time_stats,
            "explored_node_counts": explored,
            "path_lengths": lengths,
            "found_solution": found,
            "recommendations": self._recommend(names, found, time_stats, explored, lengths),
        }

    @staticmethod
    def _recommend(
        names: List[str],
        found: Dict[str, bool],
        time_stats: Dict[str, Dict[str, float]],
        explored: Dict[str, Dict[str, float]],
        lengths: Dict[str, Dict[str, float]],
    ) -> List[str]:
        solved = [n for n in names if found[n]]
        if not solved:
            return ["No algorithm found a path: check maze connectivity and that start/end are open cells."]
        recs: List[str] = []
        fastest = min(solved, key=lambda n: time_stats[n]["mean"])
        recs.append(
            f"Fastest average search time: {fastest} ({time_stats[fastest]['mean'] * 1000:.3f} ms)."
        )
        fewest = min(solved, key=lambda n: explored[n]["mean"])
        recs.append(f"Fewest explored nodes: {fewest} ({explored[fewest]['mean']:.0f} nodes).")
        shortest = min(lengths[n]["mean"] for n in solved)
        optimal = [n for n in solved if lengths[n]["mean"] == shortest]
        recs.append(f"Shortest path length: {int(shortest)} cells, achieved by: {', '.join(optimal)}.")
        if "dfs" in solved and "dfs" not in optimal:
            recs.append("DFS does not guarantee the shortest path; prefer BFS or A* when path quality matters.")
        best = min(optimal, key=lambda n: time_stats[n]["mean"])
        recs.append(f"Recommended algorithm: {best} (optimal path, fastest among optimal solvers).")
        return recs

    def evaluate_complexity(self, maze_matrix: Any, start_point: Any = None, end_point: Any = None) -> Dict[str, Any]:
        """Assess maze complexity.

        Score = path_length + 2 * branch_points + dead_ends + 0.05 * open_cells.
        Difficulty: easy (<80), medium (<200), hard (<400), expert (>=400).
        Default start is the first open cell (row-major), default end the last.
        """
        def fail(message: str) -> Dict[str, Any]:
            return {"success": False, "error": message, "complexity_score": 0.0, "path_length": 0,
                    "branch_points": 0, "dead_ends": 0, "open_cells": 0, "difficulty_level": None}

        try:
            grid = ensure_grid(maze_matrix)
        except ValueError as exc:
            return fail(str(exc))
        open_positions = np.argwhere(grid == OPEN)
        if open_positions.shape[0] == 0:
            return fail("maze has no open cells")

        if start_point is None:
            start = (int(open_positions[0][0]), int(open_positions[0][1]))
        else:
            start = coerce_point(start_point)
            if start is None:
                return fail(f"start_point must be a [row, col] pair of integers, got {start_point!r}")
        if end_point is None:
            end = (int(open_positions[-1][0]), int(open_positions[-1][1]))
        else:
            end = coerce_point(end_point)
            if end is None:
                return fail(f"end_point must be a [row, col] pair of integers, got {end_point!r}")

        branch = 0
        dead = 0
        for r, c in open_positions:
            degree = len(list(neighbors(grid, (int(r), int(c)))))
            if degree == 1:
                dead += 1
            elif degree >= 3:
                branch += 1

        search = self.path_finder.solve("bfs", grid, list(start), list(end))
        if search.get("error"):
            return fail(search["error"])
        path_length = int(search["path_length"])
        open_count = int(open_positions.shape[0])
        score = float(path_length + 2 * branch + dead + 0.05 * open_count)

        if score < 80:
            level = "easy"
        elif score < 200:
            level = "medium"
        elif score < 400:
            level = "hard"
        else:
            level = "expert"

        return {
            "success": True,
            "error": None,
            "complexity_score": round(score, 2),
            "path_length": path_length,
            "branch_points": branch,
            "dead_ends": dead,
            "open_cells": open_count,
            "difficulty_level": level,
            "solution_found": bool(search["found_solution"]),
            "start_point": list(start),
            "end_point": list(end),
        }
