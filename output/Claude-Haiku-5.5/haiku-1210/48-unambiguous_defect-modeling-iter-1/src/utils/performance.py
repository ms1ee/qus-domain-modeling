"""Algorithm performance comparison and maze complexity evaluation."""

from __future__ import annotations

from typing import Any, Dict, List, Optional, Tuple

from algorithms.common import (
    bfs_distances,
    count_components,
    farthest_from,
    is_int_value,
    normalize_maze,
    normalize_point,
    open_neighbors,
)
from config import Config
from path_finder import SOLVERS, PathFinder

DISPLAY_NAMES = {"dfs": "DFS", "bfs": "BFS", "astar": "A*"}


class PerformanceAnalyzer:
    """Runs and compares pathfinding algorithms on a maze."""

    def __init__(self, path_finder: Optional[PathFinder] = None,
                 config: Optional[Config] = None) -> None:
        self.path_finder = path_finder if path_finder is not None else PathFinder()
        self.config = config if config is not None else Config()
        self.algorithms: List[str] = list(SOLVERS.keys())
        self.iterations = int(self.config.get("default_iterations", 3))

    def compare_algorithms(self, maze_matrix, start_point, end_point,
                           algorithms=None, iterations=None) -> Dict[str, Any]:
        """Run each algorithm several times and build a comparison report.

        Returns:
            dict with ``success``, ``error``, ``time_statistics``,
            ``explored_node_comparison``, ``path_length_comparison``,
            ``recommended_algorithm`` and ``recommendations`` (list of str).
        """
        report: Dict[str, Any] = {
            "success": False,
            "error": None,
            "algorithms": [],
            "iterations": 0,
            "time_statistics": {},
            "explored_node_comparison": {},
            "path_length_comparison": {},
            "found_all": False,
            "recommended_algorithm": None,
            "recommendations": [],
        }
        try:
            names = list(algorithms) if algorithms is not None \
                else list(self.config.get("default_algorithms", list(SOLVERS.keys())))
            if not names:
                raise ValueError("algorithms list must not be empty")
            keys: List[str] = []
            for name in names:
                key = str(name).strip().lower()
                if key not in SOLVERS:
                    raise ValueError(f"unsupported algorithm {name!r}; choose from dfs, bfs, astar")
                if key not in keys:
                    keys.append(key)

            runs = self.iterations if iterations is None else iterations
            if not is_int_value(runs) or runs < 1:
                raise ValueError("iterations must be a positive integer")
            runs = int(runs)

            maze = normalize_maze(maze_matrix)
            start = normalize_point(start_point, maze.shape, "start_point")
            end = normalize_point(end_point, maze.shape, "end_point")

            raw: Dict[str, Dict[str, Any]] = {}
            for key in keys:
                times, explored = [], []
                path_length: Optional[int] = None
                found_all = True
                for _ in range(runs):
                    outcome = self.path_finder.solve(key, maze, start, end)
                    if not outcome["found_solution"]:
                        found_all = False
                        break
                    times.append(outcome["search_time"])
                    explored.append(outcome["explored_nodes_count"])
                    path_length = outcome["path_length"]
                raw[key] = {
                    "found": found_all,
                    "times": times,
                    "explored": explored,
                    "path_length": path_length,
                }

            time_stats: Dict[str, Dict[str, float]] = {}
            explored_cmp: Dict[str, Optional[float]] = {}
            length_cmp: Dict[str, Optional[int]] = {}
            summary: Dict[str, Dict[str, Any]] = {}
            for key in keys:
                data = raw[key]
                if data["found"] and data["times"]:
                    mean_t = sum(data["times"]) / len(data["times"])
                    mean_e = sum(data["explored"]) / len(data["explored"])
                    time_stats[key] = {
                        "mean_s": mean_t,
                        "min_s": min(data["times"]),
                        "max_s": max(data["times"]),
                        "total_s": sum(data["times"]),
                        "runs": len(data["times"]),
                    }
                    explored_cmp[key] = mean_e
                    length_cmp[key] = data["path_length"]
                    summary[key] = {"mean_time": mean_t, "mean_explored": mean_e,
                                    "path_length": data["path_length"]}
                else:
                    time_stats[key] = {"mean_s": None, "min_s": None, "max_s": None,
                                       "total_s": None, "runs": 0}
                    explored_cmp[key] = None
                    length_cmp[key] = None

            best, recommendations = self._recommend(keys, summary)
            report.update({
                "success": True,
                "algorithms": keys,
                "iterations": runs,
                "time_statistics": time_stats,
                "explored_node_comparison": explored_cmp,
                "path_length_comparison": length_cmp,
                "found_all": all(raw[k]["found"] for k in keys),
                "recommended_algorithm": best,
                "recommendations": recommendations,
            })
        except (ValueError, TypeError) as exc:
            report["error"] = str(exc)
            report["recommendations"] = [f"Analysis failed: {exc}"]
        return report

    @staticmethod
    def _recommend(keys: List[str], summary: Dict[str, Dict[str, Any]]) -> Tuple[Optional[str], List[str]]:
        recs: List[str] = []
        found = [k for k in keys if k in summary]
        missing = [k for k in keys if k not in summary]
        if not found:
            recs.append("No tested algorithm found a path; verify that the start and end "
                        "points lie in the same open region.")
            return None, recs

        shortest = min(summary[k]["path_length"] for k in found)
        optimal = [k for k in found if summary[k]["path_length"] == shortest]
        best = min(optimal, key=lambda k: (summary[k]["mean_explored"], summary[k]["mean_time"]))
        recs.append(
            f"Recommended algorithm: {DISPLAY_NAMES[best]} - path length {shortest}, "
            f"mean explored nodes {summary[best]['mean_explored']:.1f}, "
            f"mean search time {summary[best]['mean_time']:.6f} s."
        )
        for k in missing:
            recs.append(f"{DISPLAY_NAMES[k]} did not find a path on this maze.")
        for k in found:
            length = summary[k]["path_length"]
            if length > shortest:
                recs.append(
                    f"{DISPLAY_NAMES[k]} returned a path of length {length}, "
                    f"{length - shortest} steps longer than the optimal {shortest}; "
                    "prefer BFS or A* when optimality matters."
                )
        if "astar" in found and "bfs" in found and summary["bfs"]["mean_explored"] > 0:
            ratio = summary["astar"]["mean_explored"] / summary["bfs"]["mean_explored"]
            recs.append(f"A* explored {ratio * 100:.1f}% of the nodes explored by BFS.")
        if "dfs" in found:
            recs.append("DFS needs little memory for a single path but does not guarantee "
                        "the shortest one.")
        fastest = min(found, key=lambda k: summary[k]["mean_time"])
        recs.append(f"Fastest on this maze: {DISPLAY_NAMES[fastest]}.")
        return best, recs


class ComplexityEvaluator:
    """Scores the structural complexity of a maze."""

    def __init__(self, config: Optional[Config] = None) -> None:
        cfg = config if config is not None else Config()
        self.thresholds = dict(cfg.get("difficulty_thresholds",
                                       {"easy": 15, "medium": 40, "hard": 80}))

    def difficulty_for(self, score: float) -> str:
        """Map a complexity score to a difficulty label."""
        if score < self.thresholds["easy"]:
            return "Easy"
        if score < self.thresholds["medium"]:
            return "Medium"
        if score < self.thresholds["hard"]:
            return "Hard"
        return "Expert"

    def evaluate(self, maze_matrix, start_point=None, end_point=None) -> Dict[str, Any]:
        """Evaluate a maze.

        When start and end are omitted, the path length is the diameter estimate
        obtained by a double BFS sweep over the open region.

        Returns:
            dict with ``success``, ``error``, ``complexity_score``, ``path_length``,
            ``branch_points``, ``dead_ends``, ``difficulty_level`` and ``statistics``.
        """
        report: Dict[str, Any] = {
            "success": False,
            "error": None,
            "complexity_score": 0.0,
            "path_length": 0,
            "branch_points": 0,
            "dead_ends": 0,
            "difficulty_level": None,
            "statistics": {},
        }
        try:
            maze = normalize_maze(maze_matrix)
            grid = maze.tolist()
            n_rows, n_cols = maze.shape
            open_cells = [(r, c) for r in range(n_rows) for c in range(n_cols) if grid[r][c] == 0]
            if not open_cells:
                raise ValueError("maze has no open cells")

            branch_points = 0
            dead_ends = 0
            for r, c in open_cells:
                degree = sum(1 for _ in open_neighbors(grid, r, c))
                if degree >= 3:
                    branch_points += 1
                elif degree == 1:
                    dead_ends += 1

            components, _ = count_components(grid)
            start_given = start_point is not None
            end_given = end_point is not None
            if start_given and end_given:
                start = normalize_point(start_point, maze.shape, "start_point")
                end = normalize_point(end_point, maze.shape, "end_point")
                distances = bfs_distances(grid, (start[0], start[1]))
                reachable = (end[0], end[1]) in distances
                path_length = distances.get((end[0], end[1]), 0)
            else:
                first, _ = farthest_from(grid, open_cells[0])
                far_cell, path_length = farthest_from(grid, first)
                start = [first[0], first[1]]
                end = [far_cell[0], far_cell[1]]
                reachable = True

            score = round(0.4 * path_length + 0.3 * branch_points + 0.3 * dead_ends, 2)
            difficulty = self.difficulty_for(score)
            report.update({
                "success": True,
                "complexity_score": score,
                "path_length": int(path_length),
                "branch_points": branch_points,
                "dead_ends": dead_ends,
                "difficulty_level": difficulty,
                "statistics": {
                    "total_cells": int(maze.size),
                    "open_cells": len(open_cells),
                    "wall_cells": int(maze.size - len(open_cells)),
                    "path_length": int(path_length),
                    "branch_points": branch_points,
                    "dead_ends": dead_ends,
                    "open_regions": components,
                    "start_point": start,
                    "end_point": end,
                    "start_end_reachable": bool(reachable),
                },
            })
        except (ValueError, TypeError) as exc:
            report["error"] = str(exc)
        return report
