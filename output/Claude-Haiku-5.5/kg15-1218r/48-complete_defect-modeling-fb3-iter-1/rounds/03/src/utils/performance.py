"""Algorithm performance comparison and maze complexity evaluation."""

from __future__ import annotations

from numbers import Integral
from typing import Any, Dict, List, Optional, Tuple

import numpy as np

from algorithms.common import OPEN, bfs_distances, check_point, normalize_maze, open_neighbors
from path_finder import PathFinder


class PerformanceAnalyzer:
    """Runs several pathfinding algorithms on one maze and compares them."""

    DEFAULT_ALGORITHMS = ("dfs", "bfs", "astar")

    def compare_algorithms(
        self,
        maze_matrix: Any,
        start_point: Any,
        end_point: Any,
        algorithms: Optional[List[str]] = None,
        iterations: int = 1,
    ) -> Dict[str, Any]:
        """Compare algorithms by time, explored nodes and path length.

        Returns:
            dict with success, error, time_statistics (per algorithm: mean/min/max
            seconds), explored_nodes_comparison, path_length_comparison,
            found_solution (per algorithm), and recommendations (list[str]).
        """
        response: Dict[str, Any] = {
            "success": False,
            "error": None,
            "time_statistics": {},
            "explored_nodes_comparison": {},
            "path_length_comparison": {},
            "found_solution": {},
            "recommendations": [],
        }
        try:
            maze = normalize_maze(maze_matrix)
            start = check_point(maze, start_point, "start_point")
            end = check_point(maze, end_point, "end_point")

            if algorithms is None:
                algorithms = list(self.DEFAULT_ALGORITHMS)
            if isinstance(algorithms, str):
                algorithms = [algorithms]
            if not algorithms:
                raise ValueError("At least one algorithm must be specified")
            names: List[str] = []
            for algorithm in algorithms:
                if not isinstance(algorithm, str) or algorithm.lower() not in PathFinder.ALGORITHMS:
                    raise ValueError(
                        f"Unsupported algorithm {algorithm!r}; "
                        f"choose from {tuple(PathFinder.ALGORITHMS)}"
                    )
                if algorithm.lower() not in names:
                    names.append(algorithm.lower())
            if isinstance(iterations, bool) or not isinstance(iterations, Integral) or iterations < 1:
                raise ValueError("iterations must be a positive integer")

            finder = PathFinder()
            for name in names:
                times: List[float] = []
                explored: List[int] = []
                lengths: List[int] = []
                found_flags: List[bool] = []
                for _ in range(int(iterations)):
                    run = finder.solve(name, maze, [start[0], start[1]], [end[0], end[1]])
                    if run["error"]:
                        raise ValueError(run["error"])
                    times.append(float(run["search_time"]))
                    explored.append(int(run["explored_nodes_count"]))
                    lengths.append(int(run["path_length"]))
                    found_flags.append(bool(run["found_solution"]))
                response["time_statistics"][name] = {
                    "mean": float(np.mean(times)),
                    "min": float(np.min(times)),
                    "max": float(np.max(times)),
                }
                response["explored_nodes_comparison"][name] = float(np.mean(explored))
                response["path_length_comparison"][name] = float(np.mean(lengths))
                response["found_solution"][name] = all(found_flags)

            response["recommendations"] = self._recommend(response)
            response["success"] = True
        except ValueError as exc:
            response["error"] = str(exc)
        return response

    @staticmethod
    def _recommend(report: Dict[str, Any]) -> List[str]:
        """Build human-readable algorithm recommendations from a comparison."""
        recommendations: List[str] = []
        found = [name for name, ok in report["found_solution"].items() if ok]
        if not found:
            recommendations.append(
                "No algorithm found a path between the start and end points; "
                "check maze connectivity."
            )
            return recommendations

        lengths = {name: report["path_length_comparison"][name] for name in found}
        shortest = min(lengths.values())
        optimal = [name for name in found if lengths[name] == shortest]
        fastest = min(found, key=lambda n: report["time_statistics"][n]["mean"])
        least_explored = min(found, key=lambda n: report["explored_nodes_comparison"][n])

        recommendations.append(
            f"Shortest path length is {shortest:g} cells; "
            f"optimal algorithm(s) on this maze: {', '.join(optimal)}."
        )
        recommendations.append(
            f"Fastest on this maze: {fastest} "
            f"(mean {report['time_statistics'][fastest]['mean']:.6f} s)."
        )
        recommendations.append(f"Fewest nodes explored: {least_explored}.")
        if "dfs" in found and lengths["dfs"] > shortest:
            recommendations.append(
                "DFS does not guarantee the shortest path here; prefer BFS or A* when "
                "path optimality matters."
            )
        if "astar" in optimal:
            recommendations.append(
                "A* is recommended for complex mazes: it returns an optimal path while "
                "usually exploring fewer nodes than BFS."
            )
        elif "bfs" in optimal:
            recommendations.append(
                "BFS is recommended for multi-path mazes where the shortest path is needed."
            )
        if "dfs" in found and len(optimal) == 1 and optimal[0] == "dfs":
            recommendations.append(
                "DFS found the shortest path here, but it is not guaranteed in general."
            )
        return recommendations


class ComplexityEvaluator:
    """Scores maze complexity from path length, branch points and dead ends.

    Score (0-100) combines three normalized components:
      40% path tortuosity (path cells relative to open cells),
      30% branch-point density (open cells with >= 3 open neighbours),
      30% dead-end density (open cells with exactly 1 open neighbour).
    """

    scoring_method = "weighted-structure-v1"

    def evaluate(
        self,
        maze_matrix: Any,
        start_point: Any = None,
        end_point: Any = None,
    ) -> Dict[str, Any]:
        """Evaluate a maze.

        When start/end are omitted, the start is the first open cell and the
        end is the open cell farthest from the start.

        Returns:
            dict with success, error, complexity_score (float), path_length (int,
            number of cells on the start-to-end path), branch_point_count,
            dead_end_count, difficulty_level (str).
        """
        response: Dict[str, Any] = {
            "success": False,
            "error": None,
            "complexity_score": 0.0,
            "path_length": 0,
            "branch_point_count": 0,
            "dead_end_count": 0,
            "difficulty_level": None,
        }
        try:
            maze = normalize_maze(maze_matrix)
            open_cells = np.argwhere(maze == OPEN)
            if len(open_cells) == 0:
                raise ValueError("Maze has no open cells")
            first = (int(open_cells[0][0]), int(open_cells[0][1]))
            start = check_point(maze, start_point, "start_point") if start_point is not None else first
            dist = bfs_distances(maze, start)
            if end_point is not None:
                end = check_point(maze, end_point, "end_point")
            else:
                index = int(np.argmax(dist))
                row, col = np.unravel_index(index, dist.shape)
                end = (int(row), int(col))
            if dist[end] < 0:
                raise ValueError("End point is not reachable from start point")

            path_length = int(dist[end]) + 1
            branch_count = 0
            dead_end_count = 0
            for row, col in open_cells:
                degree = len(open_neighbors(maze, (int(row), int(col))))
                if degree >= 3:
                    branch_count += 1
                elif degree == 1:
                    dead_end_count += 1

            total = len(open_cells)
            path_ratio = path_length / total
            branch_density = branch_count / total
            dead_density = dead_end_count / total
            score = 100.0 * (
                0.4 * min(1.0, path_ratio * 2.0)
                + 0.3 * min(1.0, branch_density * 4.0)
                + 0.3 * min(1.0, dead_density * 8.0)
            )
            response.update(
                complexity_score=round(score, 2),
                path_length=path_length,
                branch_point_count=branch_count,
                dead_end_count=dead_end_count,
                difficulty_level=self._difficulty(score),
                success=True,
            )
        except ValueError as exc:
            response["error"] = str(exc)
        return response

    @staticmethod
    def _difficulty(score: float) -> str:
        """Map a complexity score to a difficulty label."""
        if score < 25:
            return "Easy"
        if score < 50:
            return "Medium"
        if score < 75:
            return "Hard"
        return "Expert"
