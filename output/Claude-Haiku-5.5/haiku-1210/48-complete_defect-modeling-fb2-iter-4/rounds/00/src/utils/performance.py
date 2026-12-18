"""Performance analysis: algorithm comparison and maze complexity evaluation."""

from typing import Any, Dict, List, Optional

import numpy as np

from algorithms.common import PASSAGE, parse_point, prepare_maze, prepare_search_inputs
from path_finder import PathFinder

DEFAULT_ALGORITHMS = ("dfs", "bfs", "astar")
DEFAULT_ITERATIONS = 3


def _error(message: str) -> Dict[str, Any]:
    return {"success": False, "error": message}


class PerformanceAnalyzer:
    """Compares search algorithms and evaluates maze complexity."""

    def __init__(self, iterations: int = DEFAULT_ITERATIONS,
                 path_finder: Optional[PathFinder] = None):
        self.iterations = iterations
        self.path_finder = path_finder if path_finder is not None else PathFinder()

    def compare_algorithms(self, maze_matrix, start_point, end_point,
                           algorithms=None, iterations=None) -> Dict[str, Any]:
        """Run each algorithm several times and build a comparison report."""
        if algorithms is None:
            algorithms = list(DEFAULT_ALGORITHMS)
        if isinstance(algorithms, str):
            algorithms = [algorithms]
        runs = self.iterations if iterations is None else iterations
        if isinstance(runs, bool) or not isinstance(runs, (int, np.integer)) or runs < 1:
            return _error("iterations must be a positive integer")
        try:
            maze, start, end = prepare_search_inputs(maze_matrix, start_point, end_point)
        except (TypeError, ValueError) as exc:
            return _error(str(exc))

        names: List[str] = []
        supported = self.path_finder.available_algorithms()
        for alg in algorithms:
            name = str(alg).strip().lower()
            if name not in supported:
                return _error(f"unsupported algorithm '{alg}'; choose from {', '.join(supported)}")
            if name not in names:
                names.append(name)
        if not names:
            return _error("no algorithms specified")

        time_statistics: Dict[str, Dict[str, float]] = {}
        explored_comparison: Dict[str, Dict[str, float]] = {}
        path_length_comparison: Dict[str, Dict[str, Any]] = {}

        for name in names:
            times: List[float] = []
            counts: List[int] = []
            last: Dict[str, Any] = {}
            for _ in range(int(runs)):
                result = self.path_finder.solve(name, maze, start, end)
                if "error" in result:
                    return _error(result["error"])
                times.append(result["search_time"])
                counts.append(result["explored_nodes_count"])
                last = result
            time_statistics[name] = {
                "mean": float(np.mean(times)),
                "min": float(np.min(times)),
                "max": float(np.max(times)),
                "std": float(np.std(times)),
                "iterations": int(runs),
            }
            explored_comparison[name] = {
                "mean": float(np.mean(counts)),
                "min": int(np.min(counts)),
                "max": int(np.max(counts)),
            }
            path_length_comparison[name] = {
                "path_length": int(last["path_length"]),
                "found_solution": bool(last["found_solution"]),
            }

        recommendations = self._build_recommendations(
            time_statistics, explored_comparison, path_length_comparison)
        result = {
            "success": True,
            "error": None,
            "iterations": int(runs),
            "time_statistics": time_statistics,
            "explored_node_comparison": explored_comparison,
            "path_length_comparison": path_length_comparison,
            "recommendations": recommendations,
            "recommendation": " ".join(recommendations),
        }
        result["summary"] = self.format_report(result)
        return result

    @staticmethod
    def _build_recommendations(time_stats, explored, path_stats) -> List[str]:
        recs: List[str] = []
        found = [n for n in path_stats if path_stats[n]["found_solution"]]
        if not found:
            recs.append("No algorithm found a path; check that start and end are connected.")
            return recs

        fastest = min(found, key=lambda n: time_stats[n]["mean"])
        recs.append(f"Fastest on this maze: {fastest} "
                    f"(mean {time_stats[fastest]['mean']:.6f} s).")
        fewest = min(found, key=lambda n: explored[n]["mean"])
        recs.append(f"Fewest explored nodes: {fewest} "
                    f"(mean {explored[fewest]['mean']:.1f} nodes).")

        shortest = min(path_stats[n]["path_length"] for n in found)
        optimal = [n for n in found if path_stats[n]["path_length"] == shortest]
        recs.append(f"Shortest path length: {shortest} steps "
                    f"(found by {', '.join(optimal)}).")
        for n in found:
            if n not in optimal:
                recs.append(
                    f"{n} returned a path of {path_stats[n]['path_length']} steps instead of "
                    f"{shortest}; prefer bfs or astar when the shortest path matters.")

        if "astar" in found and "bfs" in found and explored["bfs"]["mean"] > 0:
            ratio = explored["astar"]["mean"] / explored["bfs"]["mean"]
            recs.append(f"A* explored {ratio * 100:.1f}% of the nodes BFS explored.")
        if "dfs" in found:
            recs.append("DFS uses the least memory for single-path search but does not "
                        "guarantee the shortest path.")
        recs.append("For large or complex mazes, A* is usually the best overall choice.")
        return recs

    @staticmethod
    def format_report(report: Dict[str, Any]) -> str:
        """Render a comparison report as human-readable text."""
        lines = ["Algorithm performance comparison",
                 f"Iterations: {report['iterations']}", "", "Time statistics (s):"]
        for name, s in report["time_statistics"].items():
            lines.append(f"  {name:<8} mean={s['mean']:.6f} min={s['min']:.6f} "
                         f"max={s['max']:.6f} std={s['std']:.6f}")
        lines.append("")
        lines.append("Explored nodes:")
        for name, s in report["explored_node_comparison"].items():
            lines.append(f"  {name:<8} mean={s['mean']:.1f} min={s['min']} max={s['max']}")
        lines.append("")
        lines.append("Path length:")
        for name, s in report["path_length_comparison"].items():
            status = "found" if s["found_solution"] else "not found"
            lines.append(f"  {name:<8} {s['path_length']} steps ({status})")
        lines.append("")
        lines.append("Recommendations:")
        for rec in report["recommendations"]:
            lines.append(f"  - {rec}")
        return "\n".join(lines)

    def evaluate_complexity(self, maze_matrix, start_point=None, end_point=None) -> Dict[str, Any]:
        """Score maze complexity from path length, branch points and dead ends.

        Default start is the first open cell and default end is the last open
        cell in row-major order.
        """
        try:
            maze = prepare_maze(maze_matrix)
        except (TypeError, ValueError) as exc:
            return _error(str(exc))
        open_cells = np.argwhere(maze == PASSAGE)
        if open_cells.shape[0] == 0:
            return _error("maze has no passable cells")
        try:
            start = (parse_point(start_point, "start_point") if start_point is not None
                     else tuple(int(v) for v in open_cells[0]))
            end = (parse_point(end_point, "end_point") if end_point is not None
                   else tuple(int(v) for v in open_cells[-1]))
            maze, start, end = prepare_search_inputs(maze, start, end)
        except (TypeError, ValueError) as exc:
            return _error(str(exc))

        search = self.path_finder.solve("astar", maze, start, end)
        solvable = bool(search["found_solution"])
        path_length = int(search["path_length"]) if solvable else 0

        passable = maze == PASSAGE
        padded = np.pad(passable, 1, constant_values=False).astype(np.int16)
        neighbor_counts = (padded[:-2, 1:-1] + padded[2:, 1:-1]
                           + padded[1:-1, :-2] + padded[1:-1, 2:])
        branch_mask = passable & (neighbor_counts >= 3)
        dead_mask = passable & (neighbor_counts == 1)
        dead_mask[start] = False
        dead_mask[end] = False
        branch_count = int(np.count_nonzero(branch_mask))
        dead_count = int(np.count_nonzero(dead_mask))

        total = int(open_cells.shape[0])
        path_ratio = path_length / total
        branch_ratio = branch_count / total
        dead_ratio = dead_count / total
        score = 100.0 * (0.4 * min(1.0, path_ratio * 2)
                         + 0.3 * min(1.0, branch_ratio * 5)
                         + 0.3 * min(1.0, dead_ratio * 5))
        score = round(score, 2)

        if not solvable:
            difficulty = "unsolvable"
        elif score < 25:
            difficulty = "easy"
        elif score < 50:
            difficulty = "medium"
        elif score < 75:
            difficulty = "hard"
        else:
            difficulty = "very hard"

        return {
            "success": True,
            "error": None,
            "complexity_score": float(score),
            "path_length": path_length,
            "branch_point_count": branch_count,
            "dead_end_count": dead_count,
            "difficulty_level": difficulty,
            "solvable": solvable,
            "passable_cell_count": total,
        }
