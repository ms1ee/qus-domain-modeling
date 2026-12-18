"""Command-line demonstration of the maze generation and solving system."""

from __future__ import annotations

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from config import Config  # noqa: E402
from maze_generator import MazeGenerator  # noqa: E402
from maze_validator import MazeValidator  # noqa: E402
from path_finder import PathFinder  # noqa: E402
from utils.performance import ComplexityEvaluator, PerformanceAnalyzer  # noqa: E402


def main() -> None:
    config = Config()
    generator = MazeGenerator(config)
    generated = generator.generate(config.get("default_generator"), 21, seed=42)
    if not generated["success"]:
        print(f"Generation failed: {generated['error']}")
        return

    maze = generated["maze_matrix"]
    start, end = generated["start_point"], generated["end_point"]
    print(f"Generated {maze.shape} maze in {generated['generation_time']:.6f} s")
    print(f"Start: {start}  End: {end}")

    validation = MazeValidator().validate(maze, start, end)
    print(f"Validation: {'passed' if validation['valid'] else validation['errors']}")

    solution = PathFinder().solve("astar", maze, start, end)
    print(f"A* found solution: {solution['found_solution']}, length {solution['path_length']}")

    report = PerformanceAnalyzer().compare_algorithms(
        maze, start, end, config.get("benchmark_algorithms"), config.get("benchmark_iterations")
    )
    for line in report.get("recommendations", []):
        print(f"- {line}")

    complexity = ComplexityEvaluator(maze).evaluate()
    print(
        f"Complexity score {complexity['complexity_score']} "
        f"({complexity['difficulty_level']}), branch points {complexity['branch_points']}, "
        f"dead ends {complexity['dead_ends']}"
    )


if __name__ == "__main__":
    main()
