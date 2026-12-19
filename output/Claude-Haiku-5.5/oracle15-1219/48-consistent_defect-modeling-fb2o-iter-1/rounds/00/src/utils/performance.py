"""Performance comparison of pathfinding algorithms and maze complexity evaluation."""

import numpy as np

from algorithms.bfs_solver import BFSSolver
from algorithms.common import open_neighbors, parse_maze, prepare_search_inputs
from path_finder import PathFinder


def _default_points(maze):
    """Pick the first and last open cells as default start and end."""
    opens = np.argwhere(maze == 0)
    if len(opens) == 0:
        raise ValueError("maze contains no open (path) cells")
    first, last = opens[0], opens[-1]
    return [int(first[0]), int(first[1])], [int(last[0]), int(last[1])]


class PerformanceAnalyzer:
    """Runs several pathfinding algorithms and compares their behaviour."""

    SPACE_COMPLEXITY = {
        "dfs": "O(V) worst case for the stack and visited matrix; typically O(depth)",
        "bfs": "O(V) for the queue, parent map and visited matrix",
        "astar": "O(V) for the open heap, g-score map and closed set; O(V log V) heap time",
    }

    def __init__(self, iterations=3):
        self.iterations = iterations

    def compare_algorithms(
        self, maze_matrix, start_point=None, end_point=None, algorithms=None, iterations=None
    ):
        """Compare algorithms on one maze.

        Args:
            maze_matrix: maze matrix (0 path, 1 wall).
            start_point: [row, col] start; defaults to first open cell.
            end_point: [row, col] end; defaults to last open cell.
            algorithms: list of "dfs", "bfs", "astar".
            iterations: number of timed runs per algorithm.

        Returns:
            dict with success, time_statistics, explored_node_comparison,
            path_length_comparison, space_complexity, recommendations, errors.
        """
        report = {
            "success": False,
            "time_statistics": {},
            "explored_node_comparison": {},
            "path_length_comparison": {},
            "space_complexity": "",
            "recommendations": [],
            "errors": {},
        }
        if iterations is None:
            iterations = self.iterations
        if isinstance(iterations, bool) or not isinstance(iterations, int) or iterations < 1:
            report["errors"]["iterations"] = "iterations must be a positive integer"
            report["recommendations"].append("Provide a positive number of iterations.")
            return report
        if algorithms is None:
            algorithms = ["dfs", "bfs", "astar"]
        if not isinstance(algorithms, (list, tuple)) or not algorithms:
            report["errors"]["algorithms"] = "algorithms must be a non-empty list"
            return report

        names = []
        for algorithm in algorithms:
            key = algorithm.strip().lower() if isinstance(algorithm, str) else None
            if key not in PathFinder.SOLVERS:
                report["errors"][str(algorithm)] = "unknown algorithm"
            elif key not in names:
                names.append(key)
        if not names:
            report["recommendations"].append("No valid algorithms were provided.")
            return report

        try:
            maze = parse_maze(maze_matrix)
            if start_point is None or end_point is None:
                default_start, default_end = _default_points(maze)
                start_point = default_start if start_point is None else start_point
                end_point = default_end if end_point is None else end_point
            maze, start, end = prepare_search_inputs(maze, start_point, end_point)
        except (TypeError, ValueError) as exc:
            report["errors"]["input"] = str(exc)
            report["recommendations"].append("Fix the maze or endpoint inputs and try again.")
            return report

        finder = PathFinder()
        stats = {}
        for name in names:
            times = []
            last = None
            for _ in range(iterations):
                result = finder.solve(name, maze, start, end)
                if not result["found_solution"]:
                    report["errors"][name] = result.get("error") or "no path found"
                    break
                times.append(result["search_time"])
                last = result
            if last is None:
                continue
            stats[name] = {
                "mean_time": float(np.mean(times)),
                "min_time": float(np.min(times)),
                "max_time": float(np.max(times)),
                "std_time": float(np.std(times)),
                "iterations": iterations,
                "explored": last["explored_nodes_count"],
                "path_length": last["path_length"],
            }

        if not stats:
            report["recommendations"].append(
                "No algorithm found a path; check maze connectivity and endpoints."
            )
            return report

        report["success"] = True
        report["time_statistics"] = {
            name: {k: v for k, v in data.items() if k.endswith("time") or k == "iterations"}
            for name, data in stats.items()
        }
        report["explored_node_comparison"] = {n: d["explored"] for n, d in stats.items()}
        report["path_length_comparison"] = {n: d["path_length"] for n, d in stats.items()}
        report["space_complexity"] = "\n".join(
            f"{name}: {self.SPACE_COMPLEXITY[name]}" for name in names if name in stats
        )
        report["recommendations"] = self._recommend(stats)
        return report

    def _recommend(self, stats):
        """Build algorithm recommendations from measured performance data."""
        recommendations = []
        shortest = min(d["path_length"] for d in stats.values())
        shortest_algs = [n for n, d in stats.items() if d["path_length"] == shortest]
        recommendations.append(
            f"Shortest path length on this maze: {shortest} "
            f"(achieved by {', '.join(shortest_algs)})."
        )
        if "bfs" in stats and stats["bfs"]["path_length"] == shortest:
            recommendations.append(
                "BFS guarantees the shortest path on unweighted mazes; prefer it for "
                "multi-path mazes where path optimality matters."
            )
        if "astar" in stats and stats["astar"]["path_length"] == shortest:
            recommendations.append(
                "A* also returns an optimal path while the Manhattan heuristic reduces the "
                "search effort; prefer it when optimality is required and the maze is large "
                "or complex."
            )
            if "bfs" in stats and stats["astar"]["explored"] < stats["bfs"]["explored"]:
                recommendations.append(
                    f"On this maze A* explored {stats['astar']['explored']} nodes versus "
                    f"BFS's {stats['bfs']['explored']}."
                )
        if "dfs" in stats:
            if stats["dfs"]["path_length"] > shortest:
                recommendations.append(
                    f"DFS found a longer path ({stats['dfs']['path_length']} vs shortest "
                    f"{shortest}); use DFS only when any valid path is acceptable and memory "
                    "is limited."
                )
            else:
                recommendations.append(
                    "DFS uses low memory and suits single-path mazes where any solution works."
                )
        fastest = min(stats, key=lambda n: stats[n]["mean_time"])
        recommendations.append(
            f"Fastest on this maze: {fastest} "
            f"(mean {stats[fastest]['mean_time']:.6f} s)."
        )
        fewest = min(stats, key=lambda n: stats[n]["explored"])
        recommendations.append(
            f"Fewest nodes explored: {fewest} ({stats[fewest]['explored']} nodes)."
        )
        return recommendations


class ComplexityEvaluator:
    """Scores maze complexity from solution length and structural features."""

    name = "complexity"

    def evaluate(self, maze_matrix, start_point=None, end_point=None):
        """Evaluate a maze.

        Complexity score = 100 * path_length / open_cells, so larger mazes with
        proportionally shorter solutions score lower. Branch points (cells with
        3+ open neighbours) and dead ends (cells with exactly one open
        neighbour, excluding start and end) are reported but not scored.

        Returns:
            dict with complexity_score, path_length, branch_points, dead_ends,
            difficulty_level, open_cells, success and error.
        """
        report = {
            "success": False,
            "complexity_score": 0.0,
            "path_length": 0,
            "branch_points": 0,
            "dead_ends": 0,
            "difficulty_level": "Unknown",
            "open_cells": 0,
            "error": None,
        }
        try:
            maze = parse_maze(maze_matrix)
            if start_point is None or end_point is None:
                default_start, default_end = _default_points(maze)
                start_point = default_start if start_point is None else start_point
                end_point = default_end if end_point is None else end_point
            maze, start, end = prepare_search_inputs(maze, start_point, end_point)
        except (TypeError, ValueError) as exc:
            report["error"] = str(exc)
            return report

        opens = np.argwhere(maze == 0)
        open_count = int(len(opens))
        branch_points = 0
        dead_ends = 0
        for row, col in opens:
            node = (int(row), int(col))
            degree = len(open_neighbors(maze, node))
            if degree >= 3:
                branch_points += 1
            elif degree == 1 and node not in (start, end):
                dead_ends += 1

        solution = BFSSolver().solve(maze, start, end)
        report["open_cells"] = open_count
        report["branch_points"] = branch_points
        report["dead_ends"] = dead_ends
        if not solution["found_solution"]:
            report["difficulty_level"] = "Unsolvable"
            report["error"] = solution.get("error") or "end point is not reachable"
            return report

        path_length = int(solution["path_length"])
        score = 100.0 * path_length / open_count if open_count else 0.0
        if score >= 15:
            difficulty = "Hard"
        elif score >= 8:
            difficulty = "Medium"
        else:
            difficulty = "Easy"
        report.update(
            success=True,
            complexity_score=round(score, 2),
            path_length=path_length,
            difficulty_level=difficulty,
        )
        return report
