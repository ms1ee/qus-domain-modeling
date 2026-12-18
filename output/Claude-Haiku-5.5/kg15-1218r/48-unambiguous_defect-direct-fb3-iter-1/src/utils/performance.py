"""Algorithm comparison and maze complexity analysis."""

import numpy as np

from algorithms.common import (
    bfs_distances,
    count_components,
    iter_neighbors,
    normalize_point,
    check_in_bounds,
    prepare_search_inputs,
    validate_maze_array,
)
from path_finder import PathFinder

_ALIASES = {"dfs": "dfs", "bfs": "bfs", "astar": "astar", "a*": "astar", "a_star": "astar"}


def _difficulty_level(score):
    if score < 25:
        return "Easy"
    if score < 50:
        return "Medium"
    if score < 75:
        return "Hard"
    return "Expert"


class PerformanceAnalyzer:
    """Compares search algorithms and evaluates maze complexity."""

    def __init__(self, path_finder=None):
        self._finder = path_finder if path_finder is not None else PathFinder()

    @staticmethod
    def _normalize_algorithms(algorithms):
        if isinstance(algorithms, str):
            algorithms = [algorithms]
        if not algorithms:
            raise ValueError("algorithms must be a non-empty list")
        names = []
        for item in algorithms:
            key = str(item).strip().lower()
            if key not in _ALIASES:
                raise ValueError(
                    f"unsupported algorithm '{item}'; choose from dfs, bfs, astar"
                )
            name = _ALIASES[key]
            if name not in names:
                names.append(name)
        return names

    def compare_algorithms(self, maze_matrix, start_point, end_point, algorithms, iterations):
        """Run each algorithm several times and build a comparison report.

        Returns:
            dict with keys: success, error, results (per-algorithm statistics),
            fastest_algorithm, fewest_explored_algorithm, shortest_path_length,
            optimal_algorithms, recommended_algorithm, recommendations (list[str]),
            report (str).
        """
        empty = {
            "success": False,
            "error": None,
            "results": {},
            "fastest_algorithm": None,
            "fewest_explored_algorithm": None,
            "shortest_path_length": None,
            "optimal_algorithms": [],
            "recommended_algorithm": None,
            "recommendations": [],
            "report": "",
        }
        try:
            names = self._normalize_algorithms(algorithms)
            if isinstance(iterations, bool) or not isinstance(iterations, (int, np.integer)):
                raise ValueError("iterations must be an integer")
            if iterations < 1:
                raise ValueError("iterations must be at least 1")
            prepare_search_inputs(maze_matrix, start_point, end_point)
        except ValueError as exc:
            empty["error"] = str(exc)
            empty["recommendations"] = ["Comparison aborted due to invalid input."]
            return empty

        results = {}
        for name in names:
            times, last, error = [], None, None
            for _ in range(int(iterations)):
                res = self._finder.solve(name, maze_matrix, start_point, end_point)
                if res.get("error"):
                    error = res["error"]
                    break
                times.append(res["search_time"])
                last = res
            if error is not None:
                results[name] = {"error": error}
                continue
            results[name] = {
                "found_solution": last["found_solution"],
                "avg_search_time": sum(times) / len(times),
                "min_search_time": min(times),
                "max_search_time": max(times),
                "explored_nodes_count": last["explored_nodes_count"],
                "path_length": last["path_length"],
                "iterations": len(times),
                "error": None,
            }

        valid = {n: r for n, r in results.items() if "error" not in r or r["error"] is None}
        valid = {n: r for n, r in valid.items() if r.get("error") is None}
        found = {n: r for n, r in valid.items() if r["found_solution"]}

        recommendations = []
        for name, res in results.items():
            if res.get("error"):
                recommendations.append(f"{name} could not be evaluated: {res['error']}")

        fastest = fewest = shortest = recommended = None
        optimal = []
        if not found:
            recommendations.append(
                "No algorithm found a path between start and end; check maze connectivity."
            )
        else:
            fastest = min(found, key=lambda n: found[n]["avg_search_time"])
            fewest = min(found, key=lambda n: found[n]["explored_nodes_count"])
            shortest = min(found[n]["path_length"] for n in found)
            optimal = [n for n in found if found[n]["path_length"] == shortest]
            recommended = min(optimal, key=lambda n: found[n]["avg_search_time"])

            recommendations.append(
                f"Recommended algorithm: {recommended} (shortest path of {shortest} steps "
                f"with the lowest average search time among optimal algorithms)."
            )
            recommendations.append(f"Fastest on average: {fastest}.")
            recommendations.append(
                f"Fewest nodes explored: {fewest} "
                f"({found[fewest]['explored_nodes_count']} nodes)."
            )
            if "bfs" in found and "astar" in found and found["bfs"]["explored_nodes_count"] > 0:
                ratio = found["astar"]["explored_nodes_count"] / found["bfs"]["explored_nodes_count"]
                if ratio <= 0.8:
                    recommendations.append(
                        f"A* explored {ratio:.0%} of the nodes explored by BFS while returning "
                        f"an equally short path; prefer A* for large or complex mazes."
                    )
                else:
                    recommendations.append(
                        f"A* explored {ratio:.0%} of the nodes explored by BFS on this maze; "
                        f"BFS is also a reasonable choice for small mazes."
                    )
            if "dfs" in found and found["dfs"]["path_length"] > shortest:
                extra = found["dfs"]["path_length"] - shortest
                recommendations.append(
                    f"DFS path is {extra} steps longer than optimal; use DFS only when any "
                    f"path suffices and memory is limited."
                )

        report_lines = ["Algorithm performance comparison", "=" * 34]
        report_lines.append(
            f"{'algorithm':<10}{'avg_time(s)':>14}{'explored':>12}{'path_len':>10}{'found':>8}"
        )
        for name in names:
            res = results[name]
            if res.get("error"):
                report_lines.append(f"{name:<10} error: {res['error']}")
                continue
            report_lines.append(
                f"{name:<10}{res['avg_search_time']:>14.6f}{res['explored_nodes_count']:>12}"
                f"{res['path_length']:>10}{str(res['found_solution']):>8}"
            )
        report_lines.append("")
        report_lines.extend(f"- {text}" for text in recommendations)

        return {
            "success": True,
            "error": None,
            "results": results,
            "fastest_algorithm": fastest,
            "fewest_explored_algorithm": fewest,
            "shortest_path_length": shortest,
            "optimal_algorithms": optimal,
            "recommended_algorithm": recommended,
            "recommendations": recommendations,
            "report": "\n".join(report_lines),
        }

    def evaluate_complexity(self, maze_matrix, start_point=None):
        """Evaluate structural complexity of a maze.

        Returns:
            dict with keys: success, error, complexity_score (0-100), difficulty_level,
            path_length, branch_points, dead_ends, statistics (dict).
        """
        try:
            validate_maze_array(maze_matrix)
            grid = np.asarray(maze_matrix) == 0
            if not grid.any():
                raise ValueError("maze contains no passable cells")
            if start_point is None:
                row, col = np.argwhere(grid)[0]
                start = (int(row), int(col))
            else:
                start = normalize_point(start_point, "start_point")
                check_in_bounds(start, grid.shape, "start_point")
                if not grid[start]:
                    raise ValueError("start_point is a wall")

            open_cells = int(np.count_nonzero(grid))
            total_cells = int(grid.size)
            dist, _order = bfs_distances(grid, start)
            path_length = max(dist.values())

            branch_points = 0
            dead_ends = 0
            for row, col in np.argwhere(grid):
                degree = sum(1 for _ in iter_neighbors(grid, (int(row), int(col))))
                if degree >= 3:
                    branch_points += 1
                elif degree == 1:
                    dead_ends += 1

            components = count_components(grid)
            size_score = 50.0 * min(1.0, open_cells / 900.0)
            path_score = 30.0 * min(1.0, path_length / 150.0)
            structure_ratio = (branch_points + dead_ends) / max(1, open_cells)
            structure_score = 20.0 * min(1.0, structure_ratio * 2.0)
            score = round(min(100.0, size_score + path_score + structure_score), 2)

            return {
                "success": True,
                "error": None,
                "complexity_score": score,
                "difficulty_level": _difficulty_level(score),
                "path_length": int(path_length),
                "branch_points": int(branch_points),
                "dead_ends": int(dead_ends),
                "statistics": {
                    "height": int(grid.shape[0]),
                    "width": int(grid.shape[1]),
                    "open_cells": open_cells,
                    "total_cells": total_cells,
                    "wall_cells": total_cells - open_cells,
                    "density": round(open_cells / total_cells, 4),
                    "path_length": int(path_length),
                    "branch_points": int(branch_points),
                    "dead_ends": int(dead_ends),
                    "components": int(components),
                    "start_point": [start[0], start[1]],
                    "reachable_cells": len(dist),
                },
            }
        except ValueError as exc:
            return {
                "success": False,
                "error": str(exc),
                "complexity_score": None,
                "difficulty_level": None,
                "path_length": None,
                "branch_points": None,
                "dead_ends": None,
                "statistics": {},
            }
