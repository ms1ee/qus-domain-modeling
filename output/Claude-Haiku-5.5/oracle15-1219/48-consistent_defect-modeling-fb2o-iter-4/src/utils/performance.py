"""Algorithm performance comparison and maze complexity evaluation."""
from __future__ import annotations

import statistics
from typing import Any, Dict, List, Optional

import numpy as np

from algorithms.common import to_grid
from config import Config
from path_finder import PathFinder

DEFAULT_ALGORITHMS = ("dfs", "bfs", "astar")
_ALGORITHM_LABELS = {"dfs": "DFS", "bfs": "BFS", "astar": "A*"}
_TIME_COMPLEXITY = {"dfs": "O(V + E)", "bfs": "O(V + E)", "astar": "O(E log V)"}
_SPACE_COMPLEXITY = {
    "dfs": "O(V) worst case (stack and visited set)",
    "bfs": "O(V) (queue and parent map)",
    "astar": "O(V) (open set, g-scores and parent map)",
}


class PerformanceAnalyzer:
    """Compare pathfinding algorithms and evaluate maze complexity."""

    def __init__(self, default_iterations: int = 5) -> None:
        self.iterations = int(default_iterations)
        self.finder = PathFinder()

    def compare_algorithms(
        self,
        maze_matrix: Any,
        start_point: Any,
        end_point: Any,
        algorithms: Optional[List[str]] = None,
        iterations: Optional[int] = None,
    ) -> Dict[str, Any]:
        """Run each algorithm several times and build a comparison report."""
        report: Dict[str, Any] = {
            "time_statistics": {},
            "explored_node_counts": {},
            "path_lengths": {},
            "found_solution": {},
            "space_complexity": {},
            "recommendations": [],
            "errors": {},
            "iterations": 0,
            "algorithms": [],
        }
        runs = self.iterations if iterations is None else iterations
        if isinstance(runs, bool) or not isinstance(runs, (int, np.integer)) or runs < 1:
            report["errors"]["iterations"] = f"iterations must be a positive integer, got {runs!r}."
            report["recommendations"].append("Provide a positive integer for iterations.")
            return report

        requested = list(algorithms) if algorithms else list(DEFAULT_ALGORITHMS)
        normalized: List[str] = []
        for name in requested:
            key = PathFinder.normalize(name)
            if key is None:
                report["errors"][str(name)] = "Unsupported algorithm."
                continue
            if key not in normalized:
                normalized.append(key)
        if not normalized:
            report["recommendations"].append("No valid algorithms were provided for comparison.")
            return report

        report["algorithms"] = normalized
        report["iterations"] = int(runs)
        results: Dict[str, Dict[str, Any]] = {}

        for key in normalized:
            samples: List[float] = []
            first: Optional[Dict[str, Any]] = None
            for _ in range(int(runs)):
                outcome = self.finder.solve(key, maze_matrix, start_point, end_point)
                if first is None:
                    first = outcome
                if outcome.get("error"):
                    break
                samples.append(float(outcome["search_time"]))
            if first is None or first.get("error"):
                report["errors"][key] = first.get("error") if first else "Unknown error."
                continue
            results[key] = first
            report["time_statistics"][key] = {
                "mean_s": statistics.mean(samples),
                "min_s": min(samples),
                "max_s": max(samples),
                "stdev_s": statistics.stdev(samples) if len(samples) > 1 else 0.0,
                "samples": len(samples),
            }
            report["explored_node_counts"][key] = first["explored_nodes_count"]
            report["path_lengths"][key] = first["path_length"]
            report["found_solution"][key] = first["found_solution"]
            report["space_complexity"][key] = {
                "time_complexity": _TIME_COMPLEXITY[key],
                "space_complexity": _SPACE_COMPLEXITY[key],
                "peak_frontier_size": first["peak_frontier_size"],
                "visited_nodes": first["explored_nodes_count"],
            }

        if results:
            report["recommendations"] = self._recommendations(report, results)
        else:
            report["recommendations"].append(
                "No algorithm could be run; check the maze, start point and end point."
            )
        return report

    @staticmethod
    def _recommendations(report: Dict[str, Any], results: Dict[str, Dict[str, Any]]) -> List[str]:
        recs: List[str] = []
        found = [key for key in results if results[key]["found_solution"]]
        if not found:
            recs.append(
                "No algorithm found a path; check that start and end points are open and connected."
            )
            return recs

        times = report["time_statistics"]
        lengths = report["path_lengths"]
        explored = report["explored_node_counts"]

        fastest = min(found, key=lambda k: times[k]["mean_s"])
        recs.append(
            f"Fastest on this maze: {_ALGORITHM_LABELS[fastest]} "
            f"(mean {times[fastest]['mean_s']:.6f} s)."
        )

        if "bfs" in found:
            recs.append(
                f"BFS guarantees the shortest path ({lengths['bfs']} nodes); "
                "use it on multi-path mazes when optimality matters."
            )
        if "dfs" in found and "bfs" in found:
            if lengths["dfs"] > lengths["bfs"]:
                extra = lengths["dfs"] - lengths["bfs"]
                recs.append(
                    f"DFS path is {extra} node(s) longer than the shortest path; DFS suits "
                    "single-path mazes and uses little memory "
                    f"(peak frontier {results['dfs']['peak_frontier_size']})."
                )
            else:
                recs.append(
                    "DFS found a shortest-length path here, but this is not guaranteed in general; "
                    "prefer BFS or A* when optimality matters."
                )
        elif "dfs" in found:
            recs.append(
                "DFS suits single-path mazes and uses little memory; it does not guarantee "
                "the shortest path."
            )

        if "astar" in found and "bfs" in found:
            if lengths["astar"] != lengths["bfs"]:
                recs.append("Warning: A* and BFS returned different path lengths; check the heuristic.")
            base = explored["bfs"]
            ratio = explored["astar"] / base if base else 1.0
            if ratio <= 0.8:
                recs.append(
                    f"A* explored {ratio * 100:.1f}% of BFS's nodes while returning a path of equal "
                    "length; prefer A* for large or complex mazes."
                )
            else:
                recs.append(
                    f"On this maze A* explored {ratio * 100:.1f}% of BFS's nodes; the heuristic gives "
                    "little advantage here, so A* is mainly beneficial on larger mazes."
                )
        elif "astar" in found:
            recs.append(
                "A* finds optimal paths with fewer explored nodes than uninformed search on "
                "large or complex mazes."
            )
        return recs

    def evaluate_complexity(
        self,
        maze_matrix: Any,
        start_point: Optional[Any] = None,
        end_point: Optional[Any] = None,
    ) -> Dict[str, Any]:
        """Evaluate maze complexity.

        The score is ``100 * (branch points + dead ends) / open cells``.
        Branch points have three or more open neighbours and dead ends have
        exactly one. Path length is the shortest path between start and end,
        which defaults to the first and last open cells in row-major order.
        """
        report: Dict[str, Any] = {
            "complexity_score": 0.0,
            "path_length": 0,
            "branch_points": 0,
            "dead_ends": 0,
            "difficulty_level": "unknown",
            "open_cells": 0,
            "maze_shape": None,
            "error": None,
        }
        try:
            grid = to_grid(maze_matrix)
        except ValueError as exc:
            report["error"] = str(exc)
            return report

        open_mask = grid == 0
        report["maze_shape"] = list(grid.shape)
        open_cells = int(np.count_nonzero(open_mask))
        report["open_cells"] = open_cells
        if open_cells == 0:
            report["error"] = "Maze has no open cells."
            return report

        positions = np.argwhere(open_mask)
        if start_point is None:
            start_point = [int(positions[0][0]), int(positions[0][1])]
        if end_point is None:
            end_point = [int(positions[-1][0]), int(positions[-1][1])]

        padded = np.pad(open_mask.astype(np.int8), 1)
        neighbors = (
            padded[:-2, 1:-1] + padded[2:, 1:-1] + padded[1:-1, :-2] + padded[1:-1, 2:]
        )
        branch_points = int(np.count_nonzero(open_mask & (neighbors >= 3)))
        dead_ends = int(np.count_nonzero(open_mask & (neighbors == 1)))

        outcome = self.finder.solve("bfs", grid, start_point, end_point)
        if outcome.get("error"):
            report["error"] = outcome["error"]
        elif outcome["found_solution"]:
            report["path_length"] = int(outcome["path_length"])
        else:
            report["error"] = "End point is not reachable from start point."

        score = round(100.0 * (branch_points + dead_ends) / open_cells, 2)
        thresholds = Config().get("difficulty_thresholds", {"easy": 10.0, "medium": 20.0, "hard": 30.0})
        if score < thresholds["easy"]:
            difficulty = "easy"
        elif score < thresholds["medium"]:
            difficulty = "medium"
        elif score < thresholds["hard"]:
            difficulty = "hard"
        else:
            difficulty = "expert"

        report.update(
            complexity_score=score,
            branch_points=branch_points,
            dead_ends=dead_ends,
            difficulty_level=difficulty,
        )
        return report
