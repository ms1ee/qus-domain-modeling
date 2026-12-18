"""Command-line demonstration of maze generation, solving, validation and analysis."""

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from maze_generator import MazeGenerator  # noqa: E402
from path_finder import PathFinder  # noqa: E402
from maze_validator import MazeValidator  # noqa: E402
from utils.performance import ComplexityEvaluator, PerformanceAnalyzer  # noqa: E402


def main():
    generator = MazeGenerator()
    result = generator.generate("dfs", (15, 15), seed=42)
    if not result["success"]:
        print(f"Generation failed: {result['error']}")
        return
    maze = result["maze_matrix"]
    start, end = result["start_point"], result["end_point"]
    print(f"Generated DFS maze of shape {maze.shape} in {result['generation_time']:.6f} s")

    validation = MazeValidator().validate(maze, start, end)
    print(f"Validation: valid={validation['valid']} {validation['error_messages']}")

    solved = PathFinder().solve("bfs", maze, start, end)
    print(f"BFS: found={solved['found_solution']} length={solved['path_length']}")

    report = PerformanceAnalyzer().compare_algorithms(maze, start, end, ["dfs", "bfs", "astar"], 3)
    for line in report["recommendations"]:
        print(f"- {line}")

    complexity = ComplexityEvaluator().evaluate(maze)
    print(f"Complexity: score={complexity['complexity_score']} level={complexity['difficulty_level']}")


if __name__ == "__main__":
    main()
