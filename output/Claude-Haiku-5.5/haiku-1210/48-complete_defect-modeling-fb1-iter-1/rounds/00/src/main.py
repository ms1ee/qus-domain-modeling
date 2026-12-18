"""Command-line demonstration of the maze generation and solving system."""

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from maze_generator import MazeGenerator  # noqa: E402
from maze_validator import MazeValidator  # noqa: E402
from path_finder import PathFinder  # noqa: E402
from utils.data_manager import DataManager  # noqa: E402
from utils.performance import ComplexityEvaluator, PerformanceAnalyzer  # noqa: E402


def main():
    """Generate, validate, solve, analyze, save and reload a maze."""
    generator = MazeGenerator()
    generated = generator.generate("dfs", [21, 21], seed=7)
    if generated["error"]:
        print(f"Generation failed: {generated['error']}")
        return
    maze = generated["maze_matrix"]
    start = generated["start_point"]
    end = generated["end_point"]
    print(f"Generated {generated['algorithm']} maze {generated['size']} "
          f"in {generated['generation_time']:.6f} s; start={start} end={end}")

    validation = MazeValidator().validate(maze, start, end)
    print(f"Validation: valid={validation['valid']} errors={validation['errors']}")

    finder = PathFinder()
    for name in ("dfs", "bfs", "astar"):
        result = finder.solve(name, maze, start, end)
        print(f"{name:>5}: found={result['found_solution']} "
              f"nodes={result['explored_nodes_count']} "
              f"length={result['path_length']} time={result['search_time']:.6f} s")

    comparison = PerformanceAnalyzer().compare_algorithms(
        maze, start, end, ["dfs", "bfs", "astar"], iterations=3
    )
    print(comparison["report"])

    complexity = ComplexityEvaluator().evaluate(maze, start, end)
    print(f"Complexity: score={complexity['complexity_score']} "
          f"level={complexity['difficulty_level']} "
          f"branches={complexity['branch_points']} dead_ends={complexity['dead_ends']}")

    reduced = generator.remove_walls(maze, 10, seed=3)
    print(f"Walls before={int((maze == 1).sum())} after={int((reduced == 1).sum())}")

    manager = DataManager()
    saved = manager.save(maze, os.path.join("data", "mazes", "demo_maze"),
                         metadata={"algorithm": "dfs", "size": [21, 21],
                                   "generation_time": generated["generation_time"]})
    print(f"Save: {saved}")
    if saved["success"]:
        loaded = manager.load(saved["path"])
        print(f"Load: success={loaded['success']} metadata={loaded['metadata']}")


if __name__ == "__main__":
    main()
