"""Algorithm performance comparison and maze complexity evaluation."""

from typing import Any, Dict, List, Optional

import numpy as np

from algorithms.common import OPEN_VALUE, check_maze_matrix, normalize_point, prepare_search
from path_finder import PathFinder

ALGORITHM_ALIASES = {
    "dfs": "dfs",
    "bfs": "bfs",
    "astar": "astar",
    "a*": "astar",
    "a_star": "astar",
    "a-star": "astar",
}
ALGORITHM_LABELS = {"dfs": "DFS", "bfs": "BFS", "astar": "A*"}
DEFAULT_ALGORITHMS = ("dfs", "bfs", "astar")


def normalize_algorithm_name(name: Any) -> str:
    """Map a user-facing algorithm name (e.g. 'A*') to 'dfs', 'bfs' or 'astar'."""
    if not isinstance(name, str):
        raise TypeError(f"Algorithm name must be a string, got {type(name).__name__}.")
    key = name.strip().lower().replace(" ", "")
    if key not in ALGORITHM_ALIASES:
        raise ValueError(f"Unknown algorithm '{name}'. Supported: DFS, BFS, A*.")
    return ALGORITHM_ALIASES[key]


def _stats(values: List[float]) -> Dict[str, float]:
    if not values:
        return {"mean": 0.0, "min": 0.0, "max": 0.0, "std": 0.0}
    arr = np.asarray(values, dtype=float)
    return {
        "mean": float(arr.mean()),
        "min": float(arr.min()),
        "max": float(arr.max()),
        "std": float(arr.std()),
    }


class PerformanceAnalyzer:
    """Compares pathfinding algorithms and evaluates maze complexity."""

    def __init__(self, iterations: int = 3) -> None:
        if isinstance(iterations, bool) or not isinstance(iterations, int) or iterations < 1:
            raise ValueError(f"iterations must be a positive integer, got {iterations!r}.")
        self.iterations = iterations
        self.finder = PathFinder()

    def compare_algorithms(
        self,
        maze_matrix: Any,
        start_point: Any,
        end_point: Any,
        algorithms: Optional[List[str]] = None,
        iterations: Optional[int] = None,
    ) -> Dict[str, Any]:
        """Run each algorithm several times and build a comparison report.

        Returns a dict with success, error, algorithms, iterations,
        found_solution, time_statistics, explored_node_comparison,
        path_length_comparison and recommendations (list[str]).
        """
        try:
            raw_names = list(DEFAULT_ALGORITHMS) if algorithms is None else algorithms
            if isinstance(raw_names, str) or not isinstance(raw_names, (list, tuple)):
                raise TypeError("algorithms must be a list of algorithm names.")
            names: List[str] = []
            for raw in raw_names:
                key = normalize_algorithm_name(raw)
                if key not in names:
                    names.append(key)
            if not names:
                raise ValueError("At least one algorithm must be specified.")

            runs = self.iterations if iterations is None else iterations
            if isinstance(runs, bool) or not isinstance(runs, int) or runs < 1:
                raise ValueError(f"iterations must be a positive integer, got {runs!r}.")

            prepare_search(maze_matrix, start_point, end_point)

            samples = {n: {"time": [], "explored": [], "length": [], "found": True} for n in names}
            for _ in range(runs):
                for name in names:
                    result = self.finder.solve(name, maze_matrix, start_point, end_point)
                    if not result["success"]:
                        raise ValueError(result["error"])
                    samples[name]["time"].append(result["search_time"])
                    samples[name]["explored"].append(result["explored_nodes_count"])
                    if result["found_solution"]:
                        samples[name]["length"].append(result["path_length"])
                    else:
                        samples[name]["found"] = False

            time_statistics = {n: _stats(samples[n]["time"]) for n in names}
            explored_node_comparison = {n: _stats(samples[n]["explored"]) for n in names}
            path_length_comparison = {
                n: {**_stats(samples[n]["length"]), "found": samples[n]["found"]} for n in names
            }
            found_solution = {n: samples[n]["found"] for n in names}

            summary = {
                n: {
                    "found": samples[n]["found"],
                    "time": time_statistics[n],
                    "explored": explored_node_comparison[n],
                    "length": path_length_comparison[n],
                }
                for n in names
            }
            recommendations = self._build_recommendations(names, summary)

            return {
                "success": True,
                "error": None,
                "algorithms": names,
                "iterations": runs,
                "found_solution": found_solution,
                "time_statistics": time_statistics,
                "explored_node_comparison": explored_node_comparison,
                "path_length_comparison": path_length_comparison,
                "recommendations": recommendations,
            }
        except Exception as exc:
            return {
                "success": False,
                "error": str(exc),
                "algorithms": [],
                "iterations": 0,
                "found_solution": {},
                "time_statistics": {},
                "explored_node_comparison": {},
                "path_length_comparison": {},
                "recommendations": [],
            }

    @staticmethod
    def _build_recommendations(names: List[str], summary: Dict[str, Dict[str, Any]]) -> List[str]:
        recommendations: List[str] = []
        found = [n for n in names if summary[n]["found"]]
        if not found:
            return ["No algorithm found a path. Check that the start and end points are connected."]

        missing = [n for n in names if n not in found]
        if missing:
            recommendations.append(
                "Algorithms that failed to find a path: "
                + ", ".join(ALGORITHM_LABELS[n] for n in missing) + "."
            )

        fastest = min(found, key=lambda n: summary[n]["time"]["mean"])
        recommendations.append(
            f"Fastest on average: {ALGORITHM_LABELS[fastest]} "
            f"({summary[fastest]['time']['mean'] * 1000:.3f} ms)."
        )

        fewest = min(found, key=lambda n: summary[n]["explored"]["mean"])
        recommendations.append(
            f"Fewest nodes explored: {ALGORITHM_LABELS[fewest]} "
            f"({summary[fewest]['explored']['mean']:.1f} nodes on average)."
        )

        optimal_length = min(summary[n]["length"]["mean"] for n in found)
        optimal = [n for n in found if summary[n]["length"]["mean"] <= optimal_length + 1e-9]
        recommendations.append(
            f"Shortest path length: {optimal_length:.0f} cells, found by "
            + ", ".join(ALGORITHM_LABELS[n] for n in optimal) + "."
        )
        for name in found:
            if name not in optimal:
                recommendations.append(
                    f"{ALGORITHM_LABELS[name]} path is longer than optimal "
                    f"({summary[name]['length']['mean']:.0f} vs {optimal_length:.0f} cells); "
                    "use BFS or A* when the shortest path matters."
                )

        if "astar" in found and "bfs" in found:
            bfs_explored = summary["bfs"]["explored"]["mean"]
            astar_explored = summary["astar"]["explored"]["mean"]
            if bfs_explored > 0:
                ratio = astar_explored / bfs_explored
                if ratio <= 0.8:
                    recommendations.append(
                        f"A* explored {(1 - ratio) * 100:.0f}% fewer nodes than BFS; "
                        "recommended for large or complex mazes."
                    )
                else:
                    recommendations.append(
                        f"A* explored {ratio * 100:.0f}% of the nodes BFS explored; "
                        "the saving is modest on this maze."
                    )

        if "dfs" in found:
            recommendations.append(
                "DFS has low memory usage and suits single-path searches, "
                "but its path is not guaranteed to be shortest."
            )

        best_candidates = [n for n in optimal]
        best = min(best_candidates, key=lambda n: summary[n]["explored"]["mean"])
        recommendations.append(f"Recommended algorithm for this maze: {ALGORITHM_LABELS[best]}.")
        return recommendations

    def evaluate_complexity(self, maze_matrix: Any, start_point: Any = None, end_point: Any = None) -> Dict[str, Any]:
        """Evaluate maze complexity.

        If start/end are not given, the first and last open cells (row-major)
        are used. Returns a dict with success, error, complexity_score (0-100),
        path_length, branch_point_count, dead_end_count and difficulty_level
        ("easy", "medium", "hard", "expert" or "unsolvable").
        """
        try:
            error = check_maze_matrix(maze_matrix)
            if error is not None:
                raise ValueError(error)
            open_mask = np.asarray(maze_matrix) == OPEN_VALUE
            open_cells = np.argwhere(open_mask)
            total_open = len(open_cells)
            if total_open == 0:
                raise ValueError("Maze contains no open cells.")

            if start_point is None:
                start = (int(open_cells[0][0]), int(open_cells[0][1]))
            else:
                start = normalize_point(start_point, "start_point")
            if end_point is None:
                end = (int(open_cells[-1][0]), int(open_cells[-1][1]))
            else:
                end = normalize_point(end_point, "end_point")
            prepare_search(maze_matrix, start, end)

            padded = np.pad(open_mask.astype(np.int32), 1, constant_values=0)
            neighbor_counts = (
                padded[:-2, 1:-1] + padded[2:, 1:-1] + padded[1:-1, :-2] + padded[1:-1, 2:]
            )
            branch_count = int(np.count_nonzero(open_mask & (neighbor_counts >= 3)))
            dead_end_count = int(np.count_nonzero(open_mask & (neighbor_counts == 1)))

            result = self.finder.solve("bfs", maze_matrix, list(start), list(end))
            if not result["success"]:
                raise ValueError(result["error"])
            path_length = int(result["path_length"])

            if not result["found_solution"]:
                score = 0.0
                difficulty = "unsolvable"
            else:
                path_ratio = path_length / total_open
                branch_ratio = branch_count / total_open
                dead_ratio = dead_end_count / total_open
                raw = (
                    0.4 * min(1.0, path_ratio * 4.0)
                    + 0.3 * min(1.0, branch_ratio * 5.0)
                    + 0.3 * min(1.0, dead_ratio * 5.0)
                )
                score = round(100.0 * raw, 2)
                if score < 30:
                    difficulty = "easy"
                elif score < 60:
                    difficulty = "medium"
                elif score < 80:
                    difficulty = "hard"
                else:
                    difficulty = "expert"

            return {
                "success": True,
                "error": None,
                "complexity_score": float(score),
                "path_length": path_length,
                "branch_point_count": branch_count,
                "dead_end_count": dead_end_count,
                "difficulty_level": difficulty,
            }
        except Exception as exc:
            return {
                "success": False,
                "error": str(exc),
                "complexity_score": 0.0,
                "path_length": 0,
                "branch_point_count": 0,
                "dead_end_count": 0,
                "difficulty_level": "unknown",
            }
