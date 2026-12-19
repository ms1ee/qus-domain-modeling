"""Performance analysis: algorithm comparison and maze complexity evaluation."""

import statistics

import numpy as np

from config import DEFAULT_ITERATIONS, DIFFICULTY_LEVELS, DIRECTIONS, EXPERT_LABEL, PATH, SUPPORTED_SOLVERS
from maze_validator import check_matrix, check_point
from path_finder import PathFinder


class PerformanceAnalyzer:
    """Compares pathfinding algorithms and evaluates maze complexity."""

    def __init__(self, path_finder=None):
        self._finder = path_finder or PathFinder()

    def compare_algorithms(self, maze_matrix, start_point, end_point,
                           algorithms=SUPPORTED_SOLVERS, iterations=DEFAULT_ITERATIONS):
        """Run each algorithm several times and build a comparison report.

        Returns:
            dict with success, error, results (per algorithm: avg/min/max
            time, explored_nodes_count, path_length, found_solution),
            report (text table), recommendations (list[str]).
        """
        empty = {"success": False, "error": None, "results": {}, "report": "", "recommendations": []}

        errors = check_matrix(maze_matrix)
        if errors:
            empty["error"] = errors[0]
            return empty
        maze = np.asarray(maze_matrix)

        if isinstance(algorithms, str):
            algorithms = [algorithms]
        if not algorithms:
            empty["error"] = "algorithms must contain at least one algorithm name"
            return empty
        names = []
        for algo in algorithms:
            if not isinstance(algo, str) or algo.strip().lower() not in SUPPORTED_SOLVERS:
                empty["error"] = f"unsupported algorithm {algo!r}; choose from {list(SUPPORTED_SOLVERS)}"
                return empty
            names.append(algo.strip().lower())
        names = list(dict.fromkeys(names))

        if isinstance(iterations, bool) or not isinstance(iterations, (int, np.integer)) or iterations < 1:
            empty["error"] = "iterations must be a positive integer"
            return empty

        start, error = check_point(maze, start_point, "start_point")
        if error is not None:
            empty["error"] = error
            return empty
        end, error = check_point(maze, end_point, "end_point")
        if error is not None:
            empty["error"] = error
            return empty

        results = {}
        for name in names:
            times = []
            last = None
            for _ in range(int(iterations)):
                last = self._finder.solve(name, maze, list(start), list(end))
                times.append(last["search_time"])
            results[name] = {
                "found_solution": last["found_solution"],
                "error": last["error"],
                "iterations": int(iterations),
                "avg_time": statistics.mean(times),
                "min_time": min(times),
                "max_time": max(times),
                "explored_nodes_count": last["explored_nodes_count"],
                "path_length": last["path_length"],
            }

        return {
            "success": True,
            "error": None,
            "results": results,
            "report": self._format_report(results),
            "recommendations": self._recommend(results),
        }

    def evaluate_complexity(self, maze_matrix):
        """Evaluate the complexity of a maze.

        The start is the first open cell (row-major) and the end is the last
        open cell. Path length is measured with BFS.

        Returns:
            dict with success, error, complexity_score (0-100), difficulty_level,
            path_length, branch_points, dead_ends, open_cells, details.
        """
        result = {
            "success": False,
            "error": None,
            "complexity_score": 0.0,
            "difficulty_level": None,
            "path_length": 0,
            "branch_points": 0,
            "dead_ends": 0,
            "open_cells": 0,
            "details": {},
        }
        errors = check_matrix(maze_matrix)
        if errors:
            result["error"] = errors[0]
            return result

        maze = np.asarray(maze_matrix)
        mask = maze == PATH
        nodes = np.argwhere(mask)
        open_cells = len(nodes)
        if open_cells == 0:
            result["error"] = "maze has no open cells"
            return result

        rows, cols = maze.shape
        branch_points = 0
        dead_ends = 0
        for r, c in nodes:
            r = int(r)
            c = int(c)
            degree = 0
            for dr, dc in DIRECTIONS:
                nr, nc = r + dr, c + dc
                if 0 <= nr < rows and 0 <= nc < cols and mask[nr, nc]:
                    degree += 1
            if degree >= 3:
                branch_points += 1
            elif degree == 1:
                dead_ends += 1

        start = [int(nodes[0][0]), int(nodes[0][1])]
        end = [int(nodes[-1][0]), int(nodes[-1][1])]
        path_result = self._finder.solve("bfs", maze, start, end)
        path_length = path_result["path_length"] if path_result["found_solution"] else 0

        path_ratio = path_length / open_cells
        branch_ratio = branch_points / open_cells
        dead_ratio = dead_ends / open_cells
        score = 100.0 * (
            0.4 * min(1.0, path_ratio * 2.0)
            + 0.3 * min(1.0, branch_ratio * 4.0)
            + 0.3 * min(1.0, dead_ratio * 4.0)
        )
        score = round(min(100.0, max(0.0, score)), 2)

        difficulty = EXPERT_LABEL
        for threshold, label in DIFFICULTY_LEVELS:
            if score < threshold:
                difficulty = label
                break

        result.update({
            "success": True,
            "complexity_score": score,
            "difficulty_level": difficulty,
            "path_length": path_length,
            "branch_points": branch_points,
            "dead_ends": dead_ends,
            "open_cells": open_cells,
            "details": {
                "start_point": start,
                "end_point": end,
                "path_found": path_result["found_solution"],
                "path_ratio": round(path_ratio, 4),
                "branch_ratio": round(branch_ratio, 4),
                "dead_end_ratio": round(dead_ratio, 4),
            },
        })
        return result

    @staticmethod
    def _format_report(results):
        """Build a text table comparing algorithms."""
        lines = [
            "Algorithm | Found | Avg time (ms) | Min (ms) | Max (ms) | Explored | Path length",
            "-" * 84,
        ]
        for name, data in results.items():
            lines.append(
                f"{name:<9} | {str(data['found_solution']):<5} | "
                f"{data['avg_time'] * 1000:>13.4f} | {data['min_time'] * 1000:>8.4f} | "
                f"{data['max_time'] * 1000:>8.4f} | {data['explored_nodes_count']:>8} | "
                f"{data['path_length']:>11}"
            )
        return "\n".join(lines)

    @staticmethod
    def _recommend(results):
        """Produce algorithm recommendations from comparison results."""
        recommendations = []
        found = {k: v for k, v in results.items() if v["found_solution"]}
        if not found:
            recommendations.append(
                "No algorithm found a path; check that start_point and end_point are connected."
            )
            return recommendations

        fastest = min(found, key=lambda k: found[k]["avg_time"])
        recommendations.append(
            f"Fastest average search time: {fastest} "
            f"({found[fastest]['avg_time'] * 1000:.4f} ms)."
        )

        fewest = min(found, key=lambda k: found[k]["explored_nodes_count"])
        recommendations.append(
            f"Fewest explored nodes: {fewest} ({found[fewest]['explored_nodes_count']})."
        )

        shortest_len = min(v["path_length"] for v in found.values())
        optimal = sorted(k for k, v in found.items() if v["path_length"] == shortest_len)
        recommendations.append(
            f"Shortest path length {shortest_len} found by: {', '.join(optimal)}."
        )
        if "dfs" in found and found["dfs"]["path_length"] > shortest_len:
            recommendations.append(
                "DFS does not guarantee the shortest path; use BFS or A* when optimality matters."
            )

        if "astar" in found and "bfs" in found and found["bfs"]["explored_nodes_count"] > 0:
            a_explored = found["astar"]["explored_nodes_count"]
            b_explored = found["bfs"]["explored_nodes_count"]
            if a_explored < b_explored:
                saving = (1 - a_explored / b_explored) * 100
                recommendations.append(
                    f"A* explored {saving:.1f}% fewer nodes than BFS while keeping the optimal path."
                )
            else:
                recommendations.append(
                    "A* did not reduce explored nodes compared with BFS on this maze."
                )

        if "astar" in found and found["astar"]["path_length"] == shortest_len:
            recommended = "astar"
        elif "bfs" in found and found["bfs"]["path_length"] == shortest_len:
            recommended = "bfs"
        else:
            recommended = fastest
        recommendations.append(f"Recommended algorithm for this maze: {recommended}.")
        return recommendations
