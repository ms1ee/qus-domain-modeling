"""Example driver demonstrating generation, solving, validation and analysis."""

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from maze_generator import MazeGenerator  # noqa: E402
from maze_validator import MazeValidator  # noqa: E402
from path_finder import PathFinder  # noqa: E402
from utils.data_manager import DataManager  # noqa: E402
from utils.performance import PerformanceAnalyzer  # noqa: E402


def main():
    generator = MazeGenerator(seed=42)
    generated = generator.generate("dfs", 21)
    if not generated["success"]:
        print("Generation failed:", generated["error"])
        return
    maze = generated["maze_matrix"]
    start = generated["start_point"]
    end = generated["end_point"]
    print("Generated maze shape:", maze.shape, "in", f"{generated['generation_time']:.6f}s")
    print("Validation:", MazeValidator().validate(maze, start, end)["message"])

    finder = PathFinder()
    for algorithm in ("dfs", "bfs", "astar"):
        result = finder.solve(algorithm, maze, start, end)
        print(
            f"{algorithm}: found={result['found_solution']} "
            f"length={result['path_length']} explored={result['explored_nodes_count']}"
        )

    analyzer = PerformanceAnalyzer()
    report = analyzer.compare_algorithms(maze, start, end, ["dfs", "bfs", "astar"], 3)
    for line in report.get("recommendations", []):
        print("-", line)

    complexity = analyzer.evaluate_complexity(maze, start, end)
    if complexity["success"]:
        print(complexity["assessment"])

    manager = DataManager()
    saved = manager.save_maze(maze, os.path.join("data", "mazes", "example.npy"),
                              metadata={"algorithm": "dfs", "start": start, "end": end})
    print(saved["message"])


if __name__ == "__main__":
    main()
