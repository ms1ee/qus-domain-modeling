"""Performance comparison of pathfinding algorithms and maze complexity evaluation."""

from __future__ import annotations

import math
from typing import Dict, List, Optional

import numpy as np

from config import Config
from maze_utils import PATH_VALUE, check_matrix_basic, open_neighbors, open_cell_count
from maze_validator import MazeValidator
from path_finder import PathFinder, normalize_algorithm_name

THEORETICAL_COMPLEXITY = {
    "dfs": "Time O(V+E); space O(V) for the explicit stack and visited map",
    "bfs": "Time O(V+E); space O(V) for the queue and parent map (guarantees shortest path)",
    "astar": "Time O(E log V) with an admissible heuristic; space O(V) for the open heap and closed set",
}


class PerformanceAnalyzer:
    """Runs several algorithms repeatedly on one maze and builds a comparison report."""

    def __init__(self, iterations: int = 5) -> None:
        self.iterations = iterations
        self.last_report: Optional[dict] = None

    def compare_algorithms(self, maze_matrix, start_point, end_point, algorithms, iterations=None) -> dict:
        """Compare algorithms. Returns a report dict (see keys below) or a dict with "error"."""
        iters = self.iterations if iterations is None else iterations
        if isinstance(iters, bool) or not isinstance(iters, int) or iters < 1:
            return self._error("iterations must be a positive integer")
        if algorithms is None or isinstance(algorithms, str):
            return self._error("algorithms must be a list of algorithm names")
        try:
            raw_names = list(algorithms)
        except TypeError:
            return self._error("algorithms must be a list of algorithm names")

        names: List[str] = []
        for raw in raw_names:
            canonical = normalize_algorithm_name(raw)
            if canonical is None:
                return self._error(f"unknown algorithm {raw!r}; choose from 'dfs', 'bfs', 'astar'")
            if canonical not in names:
                names.append(canonical)
        if len(names) < 2:
            return self._error("at least two distinct algorithms are required for comparison")

        error = check_matrix_basic(maze_matrix)
        if error is not None:
            return self._error(error)

        finder = PathFinder()
        runs: Dict[str, List[dict]] = {name: [] for name in names}
        for _ in range(iters):
            for name in names:
                result = finder.solve(name, maze_matrix, start_point, end_point)
                if result["error"] is not None:
                    return self._error(result["error"])
                runs[name].append(result)

        time_stats: Dict[str, dict] = {}
        explored: Dict[str, float] = {}
        lengths: Dict[str, float] = {}
        peaks: Dict[str, float] = {}
        found: Dict[str, bool] = {}
        for name in names:
            times = np.array([r["search_time"] for r in runs[name]], dtype=float)
            time_stats[name] = {
                "mean_s": float(times.mean()),
                "min_s": float(times.min()),
                "max_s": float(times.max()),
                "std_s": float(times.std()),
            }
            explored[name] = float(np.mean([r["explored_nodes_count"] for r in runs[name]]))
            lengths[name] = float(np.mean([r["path_length"] for r in runs[name]]))
            peaks[name] = float(np.mean([r["peak_memory_entries"] for r in runs[name]]))
            found[name] = all(r["found_solution"] for r in runs[name])

        recommendations = self._build_recommendations(
            names, iters, time_stats, explored, lengths, peaks, found
        )
        report = {
            "algorithms": names,
            "iterations": iters,
            "time_statistics": time_stats,
            "explored_node_comparison": explored,
            "path_length_comparison": lengths,
            "space_complexity": {
                "theoretical": {name: THEORETICAL_COMPLEXITY[name] for name in names},
                "peak_memory_entries": peaks,
            },
            "solution_found": found,
            "recommendations": recommendations,
            "error": None,
        }
        self.last_report = report
        return report

    @staticmethod
    def _build_recommendations(names, iters, time_stats, explored, lengths, peaks, found) -> List[str]:
        recs: List[str] = []
        solved = [n for n in names if found[n]]
        unsolved = [n for n in names if not found[n]]
        if not solved:
            return ["No selected algorithm found a path; verify that start and end are connected."]
        if unsolved:
            recs.append(
                f"No path found by {', '.join(u.upper() for u in unsolved)}; their metrics are not comparable."
            )

        fastest = min(solved, key=lambda n: time_stats[n]["mean_s"])
        recs.append(
            f"Fastest on this maze: {fastest.upper()} (mean {time_stats[fastest]['mean_s'] * 1000:.3f} ms "
            f"over {iters} run(s))."
        )

        shortest = min(lengths[n] for n in solved)
        optimal = [n for n in solved if abs(lengths[n] - shortest) < 1e-9]
        recs.append(
            f"Shortest path length found: {int(round(shortest))} steps; "
            f"algorithms reaching it: {', '.join(o.upper() for o in optimal)}."
        )
        if "dfs" in solved and "dfs" not in optimal:
            recs.append(
                "DFS returned a longer path than the shortest one; use BFS or A* when the shortest path matters."
            )
        if "bfs" in solved and "astar" in solved and explored["bfs"] > 0:
            ratio = explored["astar"] / explored["bfs"]
            if ratio < 0.8:
                recs.append(
                    f"A* explored {ratio * 100:.1f}% of the nodes BFS explored, so it suits larger or "
                    "more complex mazes where the heuristic prunes the search effectively."
                )
            else:
                recs.append(
                    f"A* explored {ratio * 100:.1f}% of BFS's nodes here; its heuristic bookkeeping gives "
                    "little benefit on small or simple mazes, so BFS is sufficient."
                )
        low_memory = min(solved, key=lambda n: peaks[n])
        recs.append(
            f"Lowest peak memory: {low_memory.upper()} (about {peaks[low_memory]:.0f} entries); "
            "DFS suits single-path, memory-constrained use." if low_memory == "dfs" else
            f"Lowest peak memory: {low_memory.upper()} (about {peaks[low_memory]:.0f} entries)."
        )
        best_optimal = min(optimal, key=lambda n: time_stats[n]["mean_s"])
        recs.append(f"Recommended when a guaranteed shortest path is required: {best_optimal.upper()}.")
        return recs

    @staticmethod
    def _error(message: str) -> dict:
        return {
            "algorithms": [],
            "iterations": 0,
            "time_statistics": {},
            "explored_node_comparison": {},
            "path_length_comparison": {},
            "space_complexity": {},
            "solution_found": {},
            "recommendations": [],
            "error": message,
        }


class ComplexityEvaluator:
    """Scores maze complexity from decision points and solution length.

    complexity_score = 100 * (branch_points + dead_ends) / open_cells
                       + 100 / sqrt(open_cells)
    The second term gives smaller mazes a higher score for equal structural density.
    """

    def __init__(self, name: str = "ComplexityEvaluator", config: Optional[Config] = None) -> None:
        self.name = name
        self.config = config if config is not None else Config()
        self._validator = MazeValidator()

    def evaluate(self, maze_matrix, start_point=None, end_point=None) -> dict:
        """Evaluate a maze. Start/end default to the first and last passable cells."""
        report = self._validator.validate(maze_matrix)
        if not report["valid"]:
            return self._error("; ".join(report["error_messages"]))

        open_cells = np.argwhere(maze_matrix == PATH_VALUE)
        if open_cells.size == 0:
            return self._error("maze contains no passable cells")
        if start_point is None:
            start_point = [int(open_cells[0][0]), int(open_cells[0][1])]
        if end_point is None:
            end_point = [int(open_cells[-1][0]), int(open_cells[-1][1])]

        result = PathFinder().solve("bfs", maze_matrix, start_point, end_point)
        if result["error"] is not None:
            return self._error(result["error"])
        if not result["found_solution"]:
            return self._error("end point is not reachable from start point")

        branch_points = 0
        dead_ends = 0
        for row, col in open_cells:
            degree = len(open_neighbors(maze_matrix, (int(row), int(col))))
            if degree >= 3:
                branch_points += 1
            elif degree == 1:
                dead_ends += 1

        total_open = open_cell_count(maze_matrix)
        density = (branch_points + dead_ends) / total_open
        score = 100.0 * density + 100.0 / math.sqrt(total_open)

        return {
            "complexity_score": round(score, 2),
            "path_length": int(result["path_length"]),
            "branch_points": branch_points,
            "dead_ends": dead_ends,
            "difficulty_level": self._difficulty(score),
            "open_cells": total_open,
            "start_point": [int(start_point[0]), int(start_point[1])],
            "end_point": [int(end_point[0]), int(end_point[1])],
            "error": None,
        }

    def _difficulty(self, score: float) -> str:
        for limit, label in self.config.complexity_thresholds:
            if score <= limit:
                return label
        return self.config.difficulty_top_label

    @staticmethod
    def _error(message: str) -> dict:
        return {
            "complexity_score": 0.0,
            "path_length": 0,
            "branch_points": 0,
            "dead_ends": 0,
            "difficulty_level": "",
            "open_cells": 0,
            "start_point": None,
            "end_point": None,
            "error": message,
        }
