"""Performance comparison of search algorithms and maze complexity evaluation."""

import statistics
from typing import Any, Dict, List, Optional, Tuple

import numpy as np

import config
from algorithms.common import (bfs_distances, count_open_components, parse_point,
                               prepare_search_inputs, validate_maze_array)
from path_finder import PathFinder, normalize_algorithm, SOLVERS


def _count_junctions(open_mask: np.ndarray) -> Tuple[int, int]:
    """Return (branch_points, dead_ends) counted over open cells."""
    padded = np.pad(open_mask.astype(np.int32), 1, mode="constant", constant_values=0)
    neighbours = (padded[:-2, 1:-1] + padded[2:, 1:-1]
                  + padded[1:-1, :-2] + padded[1:-1, 2:])
    branch = int(np.sum(open_mask & (neighbours >= 3)))
    dead = int(np.sum(open_mask & (neighbours == 1)))
    return branch, dead


class PerformanceAnalyzer:
    """Compare search algorithms and evaluate maze complexity."""

    def __init__(self, path_finder: Optional[PathFinder] = None) -> None:
        self.path_finder = path_finder if path_finder is not None else PathFinder()

    @staticmethod
    def _normalize_algorithms(algorithms: Any) -> List[str]:
        if algorithms is None:
            return list(config.SUPPORTED_SOLVERS)
        if isinstance(algorithms, str):
            algorithms = [algorithms]
        if not isinstance(algorithms, (list, tuple)):
            raise ValueError("algorithms must be a list of algorithm names")
        names: List[str] = []
        for item in algorithms:
            key = normalize_algorithm(item)
            if key not in SOLVERS:
                raise ValueError(f"unsupported algorithm '{item}'; supported: dfs, bfs, astar")
            if key not in names:
                names.append(key)
        if not names:
            raise ValueError("at least one algorithm must be specified")
        return names

    def compare_algorithms(self, maze_matrix: Any, start_point: Any, end_point: Any,
                           algorithms: Optional[List[str]] = None,
                           iterations: int = config.DEFAULT_ITERATIONS) -> Dict[str, Any]:
        """Run each algorithm several times and build a comparison report.

        Returns a dict with: success, error, results (per-algorithm timing, explored
        nodes and path length), comparison, recommendations (list[str]),
        recommended_algorithm.
        """
        report: Dict[str, Any] = {
            "success": False, "error": None, "iterations": iterations,
            "algorithms": [], "results": {}, "comparison": {},
            "recommendations": [], "recommended_algorithm": None,
        }
        try:
            if isinstance(iterations, bool) or not isinstance(iterations, (int, np.integer)) \
                    or iterations < 1:
                raise ValueError("iterations must be a positive integer")
            names = self._normalize_algorithms(algorithms)
            grid, start, end = prepare_search_inputs(maze_matrix, start_point, end_point)
            report["algorithms"] = names

            results: Dict[str, Dict[str, Any]] = {}
            for name in names:
                times: List[float] = []
                last: Optional[Dict[str, Any]] = None
                for _ in range(int(iterations)):
                    res = self.path_finder.solve(name, grid, start, end)
                    if res.get("error"):
                        raise ValueError(f"{name} failed: {res['error']}")
                    times.append(res["search_time"])
                    last = res
                results[name] = {
                    "found_solution": last["found_solution"],
                    "path_length": last["path_length"],
                    "explored_nodes_count": last["explored_nodes_count"],
                    "avg_time": statistics.mean(times),
                    "min_time": min(times),
                    "max_time": max(times),
                    "std_time": statistics.pstdev(times),
                    "iterations": int(iterations),
                }
            report["results"] = results

            found = [n for n in names if results[n]["found_solution"]]
            recommendations: List[str] = []
            comparison: Dict[str, Any] = {
                "explored_nodes": {n: results[n]["explored_nodes_count"] for n in names},
                "path_lengths": {n: results[n]["path_length"] for n in names},
                "avg_times": {n: results[n]["avg_time"] for n in names},
            }
            if not found:
                recommendations.append(
                    "No algorithm found a path; verify that the start and end points are connected.")
            else:
                best_len = min(results[n]["path_length"] for n in found)
                optimal = [n for n in found if results[n]["path_length"] == best_len]
                fastest = min(found, key=lambda n: results[n]["avg_time"])
                least_explored = min(found, key=lambda n: results[n]["explored_nodes_count"])
                recommended = min(optimal, key=lambda n: (results[n]["avg_time"],
                                                          results[n]["explored_nodes_count"]))
                report["recommended_algorithm"] = recommended
                comparison.update({
                    "shortest_path_length": best_len,
                    "optimal_algorithms": optimal,
                    "fastest_algorithm": fastest,
                    "least_explored_algorithm": least_explored,
                    "path_length_gap": {n: results[n]["path_length"] - best_len for n in found},
                })
                recommendations.append(
                    f"Use {recommended} when the shortest path is required: path length "
                    f"{best_len}, average time {results[recommended]['avg_time']:.6f}s.")
                recommendations.append(
                    f"{fastest} had the lowest average search time "
                    f"({results[fastest]['avg_time']:.6f}s).")
                recommendations.append(
                    f"{least_explored} explored the fewest nodes "
                    f"({results[least_explored]['explored_nodes_count']}); "
                    "prefer it when memory or node expansions are constrained.")
                if "dfs" in found:
                    dfs_len = results["dfs"]["path_length"]
                    if dfs_len > best_len:
                        recommendations.append(
                            f"DFS uses little memory but its path length is {dfs_len} versus "
                            f"the optimal {best_len}; use it only when any valid path is acceptable.")
                    else:
                        recommendations.append(
                            "DFS returned an optimal-length path on this maze, but this is not "
                            "guaranteed in general.")
                if "bfs" in found and "astar" in found:
                    bfs_exp = results["bfs"]["explored_nodes_count"]
                    astar_exp = results["astar"]["explored_nodes_count"]
                    if bfs_exp > 0 and astar_exp < bfs_exp:
                        saving = (1.0 - astar_exp / bfs_exp) * 100.0
                        recommendations.append(
                            f"A* explored {saving:.1f}% fewer nodes than BFS while keeping the "
                            "optimal path length; recommended for large or complex mazes.")
                    else:
                        recommendations.append(
                            "A* did not reduce explored nodes compared with BFS on this maze; "
                            "both are suitable for finding the shortest path.")
            report["comparison"] = comparison
            report["recommendations"] = recommendations
            report["success"] = True
        except ValueError as exc:
            report["error"] = str(exc)
        except Exception as exc:
            report["error"] = f"unexpected error during comparison: {exc}"
        return report

    def evaluate_complexity(self, maze_matrix: Any, start_point: Any = None,
                            end_point: Any = None) -> Dict[str, Any]:
        """Evaluate structural complexity of a maze.

        If start_point is omitted the first open cell (row-major) is used. If end_point
        is omitted the reachable cell farthest from the start is used.

        Returns a dict with: success, error, complexity_score, difficulty, statistics
        (path_length, branch_points, dead_ends, open_cells, wall_cells, density,
        size, connected_components, start_point, end_point).
        """
        report: Dict[str, Any] = {"success": False, "error": None, "complexity_score": None,
                                  "difficulty": None, "statistics": {}}
        try:
            grid = validate_maze_array(maze_matrix)
            open_mask = grid == 0
            open_cells = int(np.count_nonzero(open_mask))
            if open_cells == 0:
                raise ValueError("maze has no path cells")
            total = int(grid.size)

            if start_point is None:
                first = np.argwhere(open_mask)[0]
                start = (int(first[0]), int(first[1]))
            else:
                start = parse_point(start_point, grid.shape, "start_point")
                if grid[start] != 0:
                    raise ValueError(f"start_point {list(start)} is a wall cell")

            distances = bfs_distances(grid, start)
            if end_point is None:
                end = max(distances.items(), key=lambda kv: kv[1])[0]
            else:
                end = parse_point(end_point, grid.shape, "end_point")
                if grid[end] != 0:
                    raise ValueError(f"end_point {list(end)} is a wall cell")
                if end not in distances:
                    raise ValueError("end_point is not reachable from start_point")
            path_length = int(distances[end])

            branch_points, dead_ends = _count_junctions(open_mask)
            components = count_open_components(grid)
            weights = config.COMPLEXITY_WEIGHTS
            score = (weights["path_length"] * path_length
                     + weights["branch_points"] * branch_points
                     + weights["dead_ends"] * dead_ends
                     + weights["open_cells"] * open_cells)
            score = round(float(score), 2)
            difficulty = "expert"
            for limit, label in config.DIFFICULTY_THRESHOLDS:
                if score < limit:
                    difficulty = label
                    break

            report.update({
                "success": True,
                "complexity_score": score,
                "difficulty": difficulty,
                "statistics": {
                    "path_length": path_length,
                    "branch_points": branch_points,
                    "dead_ends": dead_ends,
                    "open_cells": open_cells,
                    "wall_cells": total - open_cells,
                    "density": round(open_cells / total, 4),
                    "size": [int(grid.shape[0]), int(grid.shape[1])],
                    "connected_components": components,
                    "start_point": [start[0], start[1]],
                    "end_point": [end[0], end[1]],
                },
            })
        except ValueError as exc:
            report["error"] = str(exc)
        except Exception as exc:
            report["error"] = f"unexpected error during complexity evaluation: {exc}"
        return report
