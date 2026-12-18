"""Performance comparison of pathfinding algorithms and maze complexity evaluation."""
from __future__ import annotations

import numbers
import statistics
from typing import Any, Dict, List, Optional

import numpy as np

from path_finder import PathFinder
from utils.grid_utils import (
    OPEN,
    as_binary_maze,
    bfs_distances,
    check_point_in_maze,
    farthest_cell,
    prepare_search_inputs,
)


class PerformanceAnalyzer:
    """Runs several pathfinding algorithms on the same maze and compares them."""

    def __init__(self) -> None:
        self.iterations = 1

    @staticmethod
    def _fail(message: str) -> Dict[str, Any]:
        return {
            "success": False,
            "error": message,
            "time_statistics": {},
            "nodes_explored_comparison": {},
            "path_length_comparison": {},
            "recommended_algorithm": None,
            "recommendations": [],
        }

    def compare_algorithms(
        self,
        maze_matrix: Any,
        start_point: Any,
        end_point: Any,
        algorithms: List[str],
        iterations: int = 1,
    ) -> Dict[str, Any]:
        """Compare algorithms over repeated runs and recommend one."""
        if isinstance(algorithms, str) or not isinstance(algorithms, (list, tuple)):
            return self._fail("algorithms must be a list of algorithm names")
        if not algorithms:
            return self._fail("algorithms list is empty")
        if isinstance(iterations, bool) or not isinstance(iterations, numbers.Integral) or iterations < 1:
            return self._fail("iterations must be a positive integer")
        names = list(dict.fromkeys(str(a).strip().lower() for a in algorithms))
        unknown = [n for n in names if n not in PathFinder.SUPPORTED_ALGORITHMS]
        if unknown:
            return self._fail(f"unsupported algorithm(s): {unknown}")
        try:
            prepare_search_inputs(maze_matrix, start_point, end_point)
        except (TypeError, ValueError) as exc:
            return self._fail(str(exc))

        self.iterations = int(iterations)
        finder = PathFinder()
        times: Dict[str, List[float]] = {n: [] for n in names}
        explored: Dict[str, List[int]] = {n: [] for n in names}
        lengths: Dict[str, int] = {}
        found: Dict[str, bool] = {n: True for n in names}

        for _ in range(self.iterations):
            for name in names:
                res = finder.solve(name, maze_matrix, start_point, end_point)
                if res["error"]:
                    return self._fail(res["error"])
                times[name].append(res["search_time"])
                explored[name].append(res["explored_nodes_count"])
                lengths[name] = res["path_length"]
                found[name] = found[name] and res["found_solution"]

        time_stats = {
            n: {
                "mean": statistics.fmean(times[n]),
                "min": min(times[n]),
                "max": max(times[n]),
            }
            for n in names
        }
        nodes_cmp = {n: float(statistics.fmean(explored[n])) for n in names}
        length_cmp = {n: int(lengths[n]) for n in names}

        recommendations: List[str] = []
        solved = [n for n in names if found[n]]
        recommended: Optional[str] = None
        if not solved:
            recommendations.append("No algorithm found a path; check maze connectivity.")
        else:
            shortest = min(length_cmp[n] for n in solved)
            optimal = [n for n in solved if length_cmp[n] == shortest]
            recommended = min(optimal, key=lambda n: time_stats[n]["mean"])
            recommendations.append(
                f"Recommended: '{recommended}' finds an optimal path of length {shortest} "
                f"in {time_stats[recommended]['mean'] * 1000:.3f} ms on average."
            )
            if "astar" in names and "bfs" in names and nodes_cmp["bfs"] > 0:
                ratio = nodes_cmp["astar"] / nodes_cmp["bfs"]
                recommendations.append(
                    f"A* explored {ratio:.0%} of the nodes explored by BFS."
                )
            if "dfs" in solved and length_cmp["dfs"] > shortest:
                recommendations.append(
                    f"DFS path is {length_cmp['dfs'] - shortest} step(s) longer than optimal; "
                    "use BFS or A* for shortest paths."
                )
            if "dfs" in solved and nodes_cmp["dfs"] < min(
                nodes_cmp[n] for n in solved if n != "dfs"
            ) if len(solved) > 1 else False:
                recommendations.append("DFS explored the fewest nodes but does not guarantee optimality.")

        return {
            "success": True,
            "error": None,
            "algorithms": names,
            "iterations": self.iterations,
            "time_statistics": time_stats,
            "nodes_explored_comparison": nodes_cmp,
            "path_length_comparison": length_cmp,
            "recommended_algorithm": recommended,
            "recommendations": recommendations,
        }

    @staticmethod
    def format_report(report: Dict[str, Any]) -> str:
        """Render a comparison report as plain text."""
        if not report.get("success"):
            return f"Comparison failed: {report.get('error')}"
        lines = ["Algorithm performance comparison", "-" * 32]
        for name in report["algorithms"]:
            t = report["time_statistics"][name]["mean"] * 1000
            lines.append(
                f"{name:>6}: time {t:.3f} ms | explored {report['nodes_explored_comparison'][name]:.1f} "
                f"| path length {report['path_length_comparison'][name]}"
            )
        lines.append("")
        lines.extend(report["recommendations"])
        return "\n".join(lines)


class ComplexityEvaluator:
    """Scores maze complexity from path length, branch points and dead ends."""

    DEFAULT_WEIGHTS = {"path_length": 0.5, "branch_points": 0.3, "dead_ends": 0.2}
    DIFFICULTY_THRESHOLDS = (("easy", 100.0), ("medium", 300.0), ("hard", 700.0))

    def __init__(self, scoring_weights: Optional[Dict[str, float]] = None) -> None:
        self.scoring_weights = dict(self.DEFAULT_WEIGHTS)
        if scoring_weights:
            self.scoring_weights.update(scoring_weights)

    def _difficulty(self, score: float) -> str:
        for label, limit in self.DIFFICULTY_THRESHOLDS:
            if score < limit:
                return label
        return "expert"

    def evaluate(
        self,
        maze_matrix: Any,
        start_point: Optional[Any] = None,
        end_point: Optional[Any] = None,
    ) -> Dict[str, Any]:
        """Return complexity score, statistics and difficulty level.

        If endpoints are omitted, the first open cell (row-major) is the start
        and the farthest reachable cell from it is the end.
        """
        def fail(msg: str) -> Dict[str, Any]:
            return {
                "success": False,
                "error": msg,
                "complexity_score": 0.0,
                "path_length": 0,
                "branch_points": 0,
                "dead_ends": 0,
                "difficulty_level": None,
            }

        try:
            maze = as_binary_maze(maze_matrix)
            open_mask = maze == OPEN
            if not open_mask.any():
                return fail("maze has no open (path) cells")
            if start_point is None:
                first = np.argwhere(open_mask)[0]
                start = (int(first[0]), int(first[1]))
            else:
                start = check_point_in_maze(maze, start_point, "start_point")
                if maze[start] != OPEN:
                    return fail("start_point lies on a wall")
            if end_point is None:
                end = farthest_cell(maze, start)
            else:
                end = check_point_in_maze(maze, end_point, "end_point")
                if maze[end] != OPEN:
                    return fail("end_point lies on a wall")
        except (TypeError, ValueError) as exc:
            return fail(str(exc))

        distance = bfs_distances(maze, start).get(end)
        if distance is None:
            return fail("end_point is not reachable from start_point")

        padded = np.pad(open_mask.astype(np.int64), 1)
        neighbours = (
            padded[:-2, 1:-1] + padded[2:, 1:-1] + padded[1:-1, :-2] + padded[1:-1, 2:]
        )
        branch_points = int(np.count_nonzero(open_mask & (neighbours >= 3)))
        dead_ends = int(np.count_nonzero(open_mask & (neighbours == 1)))

        w = self.scoring_weights
        score = (
            w["path_length"] * distance
            + w["branch_points"] * branch_points
            + w["dead_ends"] * dead_ends
        )
        score = round(float(score), 2)
        return {
            "success": True,
            "error": None,
            "rows": int(maze.shape[0]),
            "cols": int(maze.shape[1]),
            "complexity_score": score,
            "path_length": int(distance),
            "branch_points": branch_points,
            "dead_ends": dead_ends,
            "difficulty_level": self._difficulty(score),
        }
