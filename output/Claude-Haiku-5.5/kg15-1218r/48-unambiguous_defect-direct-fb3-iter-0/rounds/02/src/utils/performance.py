"""Algorithm performance comparison and maze complexity evaluation."""

import math
import time

import numpy as np

from algorithms.common import PATH, bfs_distances, check_maze, open_neighbors, parse_point, prepare_search
from config import DEFAULT_CONFIG
from path_finder import PathFinder


class PerformanceAnalyzer:
    """Benchmark pathfinding algorithms and score maze complexity."""

    def __init__(self):
        self.finder = PathFinder()

    def compare_algorithms(self, maze_matrix, start_point, end_point, algorithms, iterations):
        """Run each algorithm several times and build a comparison report.

        Parameters:
            maze_matrix: 2-D 0/1 maze.
            start_point, end_point: [row, col] coordinates.
            algorithms: list of algorithm names, e.g. ["dfs", "bfs", "astar"].
            iterations: number of timed runs per algorithm (int >= 1).

        Returns:
            dict with success, results (per-algorithm statistics),
            time_comparison, explored_comparison, path_length_comparison,
            recommended_algorithm, recommendations (list[str]) and message.
        """
        ok, msg, grid, start, end = prepare_search(maze_matrix, start_point, end_point)
        if not ok:
            return self._error(msg)
        if isinstance(algorithms, str) or not isinstance(algorithms, (list, tuple)) or not algorithms:
            return self._error("algorithms must be a non-empty list of algorithm names")
        if isinstance(iterations, bool) or not isinstance(iterations, (int, np.integer)) or iterations < 1:
            return self._error("iterations must be a positive integer")

        names = []
        for alg in algorithms:
            key = PathFinder.normalize_algorithm(alg)
            if key is None:
                return self._error(f"unknown algorithm {alg!r}")
            if key not in names:
                names.append(key)

        results = {}
        for name in names:
            times, explored = [], []
            first = None
            all_found = True
            for _ in range(int(iterations)):
                res = self.finder.solve(name, grid, start, end)
                if first is None:
                    first = res
                times.append(res["search_time"])
                explored.append(res["explored_nodes_count"])
                all_found = all_found and res["found_solution"]
            results[name] = {
                "found_solution": first["found_solution"],
                "path_length": first["path_length"],
                "avg_time_ms": sum(times) / len(times) * 1000.0,
                "min_time_ms": min(times) * 1000.0,
                "max_time_ms": max(times) * 1000.0,
                "avg_explored_nodes": sum(explored) / len(explored),
                "iterations": int(iterations),
                "all_runs_found": all_found,
            }

        recommendations, recommended = self._recommend(results, names)
        return {
            "success": True,
            "results": results,
            "time_comparison": {n: round(results[n]["avg_time_ms"], 6) for n in names},
            "explored_comparison": {n: results[n]["avg_explored_nodes"] for n in names},
            "path_length_comparison": {n: results[n]["path_length"] for n in names},
            "recommended_algorithm": recommended,
            "recommendations": recommendations,
            "message": f"Compared {len(names)} algorithm(s) over {iterations} iteration(s)",
        }

    def evaluate_complexity(self, maze_matrix, start_point=None, end_point=None):
        """Compute structural statistics and a complexity score for a maze.

        The score is sqrt(open_cells) * (1 + branch_ratio + dead_end_ratio
        + path_length / open_cells), so it grows with maze size and with
        structural intricacy. Default start is the first open cell in
        row-major order; default end is the cell farthest from the start.

        Returns:
            dict with success, complexity_score, difficulty, statistics and message.
        """
        ok, msg, grid = check_maze(maze_matrix)
        if not ok:
            return self._error(msg)
        open_cells = int(np.count_nonzero(grid == PATH))
        if open_cells == 0:
            return self._error("maze contains no open (path) cells")

        rows, cols = grid.shape
        branch = dead = corridor = 0
        for r in range(rows):
            for c in range(cols):
                if grid[r, c] != PATH:
                    continue
                degree = sum(1 for _ in open_neighbors(grid, (r, c)))
                if degree >= 3:
                    branch += 1
                elif degree == 1:
                    dead += 1
                elif degree == 2:
                    corridor += 1

        if start_point is None:
            first = np.argwhere(grid == PATH)[0]
            start = (int(first[0]), int(first[1]))
        else:
            ok, msg, start = parse_point(start_point, grid.shape, "start_point")
            if not ok:
                return self._error(msg)
            if grid[start[0], start[1]] != PATH:
                return self._error(f"start_point {list(start)} is a wall")

        dist = bfs_distances(grid, start)
        if end_point is None:
            reachable_vals = dist.max()
            idx = np.argwhere(dist == reachable_vals)[-1]
            end = (int(idx[0]), int(idx[1]))
        else:
            ok, msg, end = parse_point(end_point, grid.shape, "end_point")
            if not ok:
                return self._error(msg)
            if grid[end[0], end[1]] != PATH:
                return self._error(f"end_point {list(end)} is a wall")

        reachable = bool(dist[end[0], end[1]] >= 0)
        path_length = int(dist[end[0], end[1]]) if reachable else 0
        branch_ratio = branch / open_cells
        dead_ratio = dead / open_cells
        score = math.sqrt(open_cells) * (1.0 + branch_ratio + dead_ratio + path_length / open_cells)
        score = round(score, 2)

        statistics = {
            "rows": rows,
            "cols": cols,
            "total_cells": rows * cols,
            "open_cells": open_cells,
            "wall_cells": rows * cols - open_cells,
            "start_point": [start[0], start[1]],
            "end_point": [end[0], end[1]],
            "reachable": reachable,
            "path_length": path_length,
            "branch_points": branch,
            "dead_ends": dead,
            "corridor_cells": corridor,
            "branch_ratio": round(branch_ratio, 4),
            "dead_end_ratio": round(dead_ratio, 4),
        }
        return {
            "success": True,
            "complexity_score": score,
            "difficulty": self._difficulty(score),
            "statistics": statistics,
            "message": "Complexity evaluated",
        }

    @staticmethod
    def _difficulty(score):
        thresholds = DEFAULT_CONFIG["difficulty_thresholds"]
        if score < thresholds["easy"]:
            return "Easy"
        if score < thresholds["medium"]:
            return "Medium"
        if score < thresholds["hard"]:
            return "Hard"
        return "Expert"

    @staticmethod
    def _recommend(results, names):
        recommendations = []
        found = [n for n in names if results[n]["found_solution"]]
        if not found:
            recommendations.append(
                "No requested algorithm found a path; check maze connectivity and the start/end points."
            )
            return recommendations, None

        shortest = min(results[n]["path_length"] for n in found)
        optimal = [n for n in found if results[n]["path_length"] == shortest]
        fastest = min(found, key=lambda n: results[n]["avg_time_ms"])
        least = min(found, key=lambda n: results[n]["avg_explored_nodes"])
        recommended = min(
            optimal,
            key=lambda n: (results[n]["avg_explored_nodes"], results[n]["avg_time_ms"]),
        )

        recommendations.append(
            f"Fastest average search: {fastest} ({results[fastest]['avg_time_ms']:.3f} ms)."
        )
        recommendations.append(
            f"Fewest explored nodes: {least} ({results[least]['avg_explored_nodes']:.1f} nodes on average)."
        )
        recommendations.append(f"Shortest path length found: {shortest} steps.")
        for n in found:
            extra = results[n]["path_length"] - shortest
            if extra > 0:
                recommendations.append(
                    f"{n} path is {extra} steps longer than optimal; avoid it when optimality matters."
                )
        if "astar" in found and "bfs" in found and results["bfs"]["avg_explored_nodes"] > 0:
            ratio = results["astar"]["avg_explored_nodes"] / results["bfs"]["avg_explored_nodes"] * 100.0
            recommendations.append(f"A* explored {ratio:.1f}% of the nodes explored by BFS.")
        recommendations.append(
            f"Recommended algorithm: {recommended} (optimal path with the fewest explored nodes)."
        )
        return recommendations, recommended

    @staticmethod
    def _error(message):
        return {
            "success": False,
            "results": {},
            "time_comparison": {},
            "explored_comparison": {},
            "path_length_comparison": {},
            "recommended_algorithm": None,
            "recommendations": [],
            "complexity_score": None,
            "difficulty": None,
            "statistics": {},
            "message": message,
        }
